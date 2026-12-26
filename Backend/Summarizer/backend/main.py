"""Summarizer: summaries of YouTube videos and web pages, and blog posts written from them.

Run locally:            uvicorn main:app --port 8003
Interactive API docs:   /docs
"""

import ipaddress
import logging
import re
import threading
import time
from collections.abc import Callable

from config import (
    CORS_ORIGINS,
    GEMINI_KEY,
    LOG_LEVEL,
    MAX_SUMMARY_CHARS,
    MAX_URL_LENGTH,
    RAPIDAPI_KEY,
    RATE_LIMIT,
)
from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sources import SourceError, fetch_page, fetch_transcript
from writing import ModelError, ModelNotConfiguredError, get_llm, summarize, write_blog

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("summarizer")

LANGUAGE = re.compile(r"[a-z]{2,3}(-[a-z]{2,4})?")

app = FastAPI(title="AI Summarizer + Blog Writer API", version="3.0")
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
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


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


# ------------------------------------------------------------------ sources
def source_text(url: str, kind: str, language: str) -> str:
    """What the video or page has to say. Raises SourceError when there is nothing to read."""
    text = fetch_transcript(url, language) if kind == "youtube" else fetch_page(url)
    if len(text) < 40:
        raise SourceError("There is almost no text at that address to summarize.")
    return text


# ------------------------------------------------------------------ routes
@app.get("/")
def home():
    return {"message": "AI Summarizer + Blog Writer Backend Running 🚀"}


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "summarizer",
        "model_configured": bool(GEMINI_KEY),
        "transcript_source": "rapidapi" if RAPIDAPI_KEY else "youtube",
    }


def run(
    request: Request,
    url: str,
    lang: str,
    work: Callable[[str, str], dict],
) -> dict:
    """What every endpoint shares: limit, validation, and errors the page can show."""
    if not allow_request(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again in a minute.")

    url, lang = url.strip(), lang.strip().lower()
    if not url or len(url) > MAX_URL_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A valid URL is required.")
    if not LANGUAGE.fullmatch(lang):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "lang must be a language code such as en, hi or pt-br.")
    try:
        get_llm()
    except ModelNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The AI assistant is not configured.") from exc

    try:
        return work(url, lang)
    except (SourceError, ModelError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None


@app.get("/summarize/youtube")
def summarize_youtube_api(request: Request, url: str = Query(...), lang: str = Query("en")):
    def work(url: str, lang: str) -> dict:
        summary = summarize(source_text(url, "youtube", lang), "video transcript", lang)
        return {"type": "youtube", "language": lang, "summary": summary}

    return run(request, url, lang, work)


@app.get("/summarize/web")
def summarize_web_api(request: Request, url: str = Query(...), lang: str = Query("en")):
    def work(url: str, lang: str) -> dict:
        summary = summarize(source_text(url, "web", lang), "web page", lang)
        return {"type": "web", "language": lang, "summary": summary}

    return run(request, url, lang, work)


def blog_work(kind: str, summary: str | None) -> Callable[[str, str], dict]:
    """Write from the summary when the page sends one, otherwise straight from the source."""

    def work(url: str, lang: str) -> dict:
        text = (summary or "").strip()[:MAX_SUMMARY_CHARS]
        source_kind = "summary"
        if not text:
            text = source_text(url, kind, lang)
            source_kind = "video transcript" if kind == "youtube" else "web page"
        return {"response": write_blog(text, source_kind, lang)}

    return work


@app.get("/generate-blog/youtube")
def generate_blog_from_youtube(
    request: Request,
    url: str = Query(...),
    lang: str = Query("en"),
    summary: str | None = Query(None),
):
    return run(request, url, lang, blog_work("youtube", summary))


@app.get("/generate-blog/web")
def generate_blog_from_web(
    request: Request,
    url: str = Query(...),
    lang: str = Query("en"),
    summary: str | None = Query(None),
):
    return run(request, url, lang, blog_work("web", summary))


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
