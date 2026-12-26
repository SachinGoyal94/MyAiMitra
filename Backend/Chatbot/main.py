"""NexaGen chatbot API: user accounts and a chat endpoint with stored history.

Run locally:            uvicorn main:app --port 8000
Production (Azure):     gunicorn main:app --worker-class uvicorn.workers.UvicornWorker
Interactive API docs:   /docs
"""

import ipaddress
import logging
import os
import re
from contextlib import asynccontextmanager

from config import (
    CORS_ORIGINS,
    LOG_LEVEL,
    LOGIN_RATE_LIMIT,
    MAX_HISTORY_TURNS,
    MAX_QUESTION_LENGTH,
    REGISTER_RATE_LIMIT,
)
from database import SessionLocal, init_db
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from llm_chain import (
    ModelNotConfiguredError,
    UnknownModelError,
    available_models,
    get_chain,
    invoke_with_history,
)
from models import ChatHistory, User
from pydantic import BaseModel
from ratelimit import RateLimiter
from security import create_access_token, decode_access_token, hash_password, verify_password
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("chatbot")

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
USERNAME_RULE = "Username must be 3-32 characters: letters, digits, dot, underscore or hyphen."
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

login_limiter = RateLimiter(LOGIN_RATE_LIMIT)
register_limiter = RateLimiter(REGISTER_RATE_LIMIT)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    log.info("Chatbot service started")
    yield


app = FastAPI(title="NexaGen Chatbot API", version="2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    username = decode_access_token(token)
    if username is None:
        raise credentials_exception
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception
    return user


def client_ip(request: Request) -> str:
    """Visitor IP for rate limiting.

    Azure and Hugging Face terminate TLS in front of this app and pass the
    original address in X-Forwarded-For. The limit is a soft, per-worker guard,
    so the first forwarded address is good enough.
    """
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass  # malformed header: fall back to the direct peer
    return request.client.host if request.client else "unknown"


# ------------------------------------------------------------------ health
@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = "up"
    except Exception:
        log.exception("Database health check failed")
        database = "down"
    return {
        "status": "healthy" if database == "up" else "degraded",
        "service": "chatbot",
        "database": database,
    }


@app.get("/models")
def models():
    """The engines `/ask` accepts, so the page can offer exactly these and nothing retired."""
    return {"models": list(available_models())}


# ------------------------------------------------------------------ accounts
class RegisterUser(BaseModel):
    username: str
    password: str


@app.post("/register")
def register(payload: RegisterUser, request: Request, db: Session = Depends(get_db)):
    if not register_limiter.allow(client_ip(request)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many registration attempts. Please try again later."
        )

    username = payload.username.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, USERNAME_RULE)
    if not PASSWORD_MIN_LENGTH <= len(payload.password) <= PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters.",
        )
    if db.query(User.id).filter(User.username == username).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Username already exists")

    db.add(User(username=username, hashed_password=hash_password(payload.password)))
    try:
        db.commit()
    except IntegrityError:  # two requests racing for the same username
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Username already exists") from None
    return {"message": "Registered successfully"}


@app.post("/token")
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    if not login_limiter.allow(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Please try again in a minute.")

    user = db.query(User).filter(User.username == form_data.username.strip()).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect username or password")
    return {"access_token": create_access_token(user.username), "token_type": "bearer"}


# ------------------------------------------------------------------ chat
class AskPrompt(BaseModel):
    question: str
    engine: str
    use_history: bool = True
    max_history: int = 10


@app.post("/ask")
def ask(payload: AskPrompt, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Question cannot be empty.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Question is too long (max {MAX_QUESTION_LENGTH} characters)."
        )
    turns = min(max(payload.max_history, 1), MAX_HISTORY_TURNS)

    history: list[dict] = []
    if payload.use_history:
        # Newest N exchanges in SQL, then reversed to chronological order.
        rows = (
            db.query(ChatHistory)
            .filter(ChatHistory.user_id == user.id)
            .order_by(ChatHistory.created_at.desc(), ChatHistory.id.desc())
            .limit(turns)
            .all()
        )
        history = [
            {"question": row.question, "answer": row.answer} for row in reversed(rows) if row.question and row.answer
        ]

    try:
        answer = invoke_with_history(get_chain(payload.engine), question, history)
    except UnknownModelError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except ModelNotConfiguredError as exc:
        log.error("Model provider is not configured: missing %s", exc.setting)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "This model is not available right now.") from exc
    except Exception:
        log.exception("Model request failed (engine=%s)", payload.engine)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The AI model did not respond. Please try again.") from None
    if not answer:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The AI model returned an empty response. Please try again.")

    db.add(ChatHistory(user_id=user.id, question=question, answer=answer))
    db.commit()
    return {"answer": answer, "used_history": payload.use_history}


# ------------------------------------------------------------------ history
def _history_query(db: Session, user: User):
    # created_at has whole-second precision, so id breaks ties and keeps the order stable.
    return (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == user.id)
        .order_by(ChatHistory.created_at.desc(), ChatHistory.id.desc())
    )


@app.get("/history")
def history(
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    chats = _history_query(db, user).offset(offset).limit(limit).all()
    return [
        {"id": c.id, "question": c.question, "answer": c.answer, "created_at": c.created_at.isoformat()} for c in chats
    ]


@app.delete("/history")
def delete_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    deleted_count = db.query(ChatHistory).filter(ChatHistory.user_id == user.id).delete()
    db.commit()
    return {"message": f"Chat history cleared ({deleted_count} messages deleted)"}


@app.get("/history/count")
def history_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    count = db.query(ChatHistory).filter(ChatHistory.user_id == user.id).count()
    return {"count": count}


@app.delete("/history/{chat_id}")
def delete_specific_chat(chat_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    chat = db.query(ChatHistory).filter(ChatHistory.id == chat_id, ChatHistory.user_id == user.id).first()
    if not chat:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    db.delete(chat)
    db.commit()
    return {"message": "Chat deleted successfully"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
