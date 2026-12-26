"""Database Speaks: ask questions about a MySQL database in natural language.

Connection details arrive with each request (the user's own database). The
service opens a **read-only** session, so the model can look at data but can
never change it, and it refuses to connect to private or internal addresses.

Run locally:            uvicorn main:app --port 8005
Interactive API docs:   /docs
"""

import ipaddress
import logging
import os
import socket
import threading
import time
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_community.agent_toolkits import create_sql_agent
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel
from sqlalchemy import URL, create_engine, event
from sqlalchemy.pool import NullPool

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


GEMINI_KEY = os.getenv("GEMINI_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
CONNECT_TIMEOUT_SECONDS = 10
# The frontend proxy gives up after 60 seconds (minus up to 10s connect), so stop before that: no retry.
MODEL_TIMEOUT_SECONDS = 25
AGENT_TIME_LIMIT_SECONDS = 45
MAX_QUERY_LENGTH = 1000
# Requests per minute per client IP; 0 disables the limit.
RATE_LIMIT = max(0, _int("RATE_LIMIT", 10))
# Set to true only for local use, to allow databases on a private network.
ALLOW_PRIVATE_HOSTS = os.getenv("ALLOW_PRIVATE_HOSTS", "").strip().lower() in ("1", "true", "yes")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("db_chat")

app = FastAPI(title="Database Speaks - AI SQL Assistant", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Log the real error, return a generic message (no internals to the client)."""
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": "Internal server error", "detail": "Internal server error"})


class ChatRequest(BaseModel):
    query: str
    mysql_host: str | None = None
    mysql_user: str | None = None
    mysql_password: str | None = None
    mysql_db: str | None = None
    mysql_port: str | None = None  # default 3306


class ModelNotConfiguredError(Exception):
    pass


class AgentLimitError(Exception):
    """The agent ran out of iterations or time without an answer."""


AGENT_STOPPED = "Agent stopped due to iteration limit or time limit."


_llm: ChatGoogleGenerativeAI | None = None


def get_llm() -> ChatGoogleGenerativeAI:
    global _llm
    if not GEMINI_KEY:
        raise ModelNotConfiguredError("GEMINI_KEY is not set")
    if _llm is None:
        _llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL, google_api_key=GEMINI_KEY, timeout=MODEL_TIMEOUT_SECONDS, max_retries=0
        )
    return _llm


# ------------------------------------------------------------------ in-memory rate limit
_hits: dict[str, list[float]] = {}
_hits_lock = threading.Lock()


def allow_request(key: str, limit: int | None = None, window_seconds: float = 60.0) -> bool:
    """Sliding-window counter per key, inside this worker process."""
    if limit is None:
        limit = RATE_LIMIT
    if limit <= 0:
        return True
    now = time.monotonic()
    with _hits_lock:
        recent = [stamp for stamp in _hits.get(key, []) if now - stamp < window_seconds]
        if len(recent) >= limit:
            _hits[key] = recent
            return False
        recent.append(now)
        _hits[key] = recent
        if len(_hits) > 10000:
            _hits.clear()
    return True


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"


# ------------------------------------------------------------------ connection handling
def ensure_public_host(host: str, allow_private: bool = ALLOW_PRIVATE_HOSTS) -> None:
    """Refuse hosts that resolve to private, loopback or link-local addresses.

    Without this check anyone could make this server open connections to its
    own machine or to internal services (SSRF), including cloud metadata.
    """
    host = (host or "").strip()
    if not host or len(host) > 253:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "mysql_host must be a hostname or IP address.")
    try:
        addresses = [ipaddress.ip_address(host.strip("[]"))]  # an IP literal needs no lookup
    except ValueError:
        # An IPv6 literal would have parsed above, so ":" here means "host:port" was pasted in.
        if any(ch in host for ch in "/\\@:?# \t"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "mysql_host must be a hostname or IP address.") from None
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Could not resolve mysql_host '{host}'.") from exc
        addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
    if allow_private:
        return
    for ip in addresses:
        if not ip.is_global:  # private, loopback, link-local (incl. cloud metadata), reserved ...
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "mysql_host must be a public address; private and internal hosts are not allowed.",
            )


def parse_port(port: str | None) -> int:
    text = (port or "").strip() or "3306"
    if not (text.isascii() and text.isdigit()) or not 1 <= int(text) <= 65535:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "mysql_port must be a number between 1 and 65535.")
    return int(text)


def build_url(req: ChatRequest, port: int) -> URL:
    """Connection URL built with proper escaping (passwords may contain @, :, / ...)."""
    return URL.create(
        "mysql+mysqlconnector",
        username=(req.mysql_user or "").strip(),
        password=req.mysql_password,
        host=(req.mysql_host or "").strip(),
        port=port,
        database=(req.mysql_db or "").strip(),
    )


def make_session_read_only(dbapi_connection: Any, _record: Any) -> None:
    """Every transaction on this connection is read-only: INSERT/UPDATE/DELETE/DDL fail."""
    cursor = dbapi_connection.cursor()
    cursor.execute("SET SESSION TRANSACTION READ ONLY")
    cursor.close()


def open_database(req: ChatRequest) -> SQLDatabase:
    port = parse_port(req.mysql_port)
    ensure_public_host(req.mysql_host.strip())
    engine = create_engine(
        build_url(req, port),
        poolclass=NullPool,  # one user database per request; nothing to pool
        connect_args={"connection_timeout": CONNECT_TIMEOUT_SECONDS},
    )
    event.listen(engine, "connect", make_session_read_only)
    try:
        return SQLDatabase(engine)
    except Exception as exc:
        engine.dispose()
        log.warning("Could not open the requested database (%s)", type(exc.__cause__ or exc).__name__)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not connect to the database. Please check the host, port, user, password and database name.",
        ) from exc


def answer_question(database: SQLDatabase, query: str) -> str:
    """Run the SQL agent and return its answer as text."""
    llm = get_llm()
    toolkit = SQLDatabaseToolkit(db=database, llm=llm)
    agent = create_sql_agent(
        llm=llm,
        toolkit=toolkit,
        verbose=False,
        handle_parsing_errors="Please answer from the information you already have.",
        top_k=50,
        max_iterations=12,
        max_execution_time=AGENT_TIME_LIMIT_SECONDS,
        early_stopping_method="force",
    )
    result = agent.invoke({"input": query})
    response = str(result.get("output", result)) if isinstance(result, dict) else str(result)
    if response.startswith(AGENT_STOPPED):
        raise AgentLimitError(response)
    return response


# ------------------------------------------------------------------ routes
@app.get("/")
def root():
    return {"message": "🗣️ Welcome to Database Speaks API - FastAPI version!"}


@app.get("/health")
def health():
    return {"status": "healthy", "service": "db-chat", "model_configured": bool(GEMINI_KEY)}


@app.post("/chat")
def chat_with_database(req: ChatRequest, request: Request):
    if not allow_request(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again in a minute.")

    for field in ("query", "mysql_host", "mysql_user", "mysql_password", "mysql_db"):
        if not (getattr(req, field) or "").strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing MySQL connection parameters.")
    query = req.query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Question is too long (max {MAX_QUERY_LENGTH} characters).")

    try:
        get_llm()
    except ModelNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The AI assistant is not configured.") from exc

    database = open_database(req)
    try:
        response = answer_question(database, query)
    except HTTPException:
        raise
    except AgentLimitError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The question could not be answered in time. Try a more specific question or a smaller table.",
        ) from exc
    except Exception as exc:
        log.exception("SQL agent failed")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI assistant could not answer. Please try again."
        ) from exc
    finally:
        # langchain_community's SQLDatabase keeps the SQLAlchemy Engine on _engine (no public .engine).
        database._engine.dispose()

    return {"status": "success", "query": query, "response": response}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
