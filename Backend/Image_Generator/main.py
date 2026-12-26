"""Image Generator: a picture from a text prompt, drawn by a model on Bytez.

Run locally:            uvicorn main:app --port 8007
Interactive API docs:   /docs
"""

import base64
import ipaddress
import logging
import threading
import time
from typing import Any

from bytez import Bytez
from config import ALLOWED_MODELS, BYTEZ_API_KEY, CORS_ORIGINS, LOG_LEVEL, MAX_PROMPT_LENGTH, RATE_LIMIT
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("image_generator")

app = FastAPI(title="Image_Generator Backend", version="2.0")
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


class GenerateImageRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Prompt used to generate the image")
    model_id: str = Field(ALLOWED_MODELS[0], description="Bytez model ID; must be one of the allowed models")


class GenerateImageResponse(BaseModel):
    model_id: str
    result: Any


class NotConfiguredError(Exception):
    pass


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


# ------------------------------------------------------------------ model access
_sdk: Bytez | None = None


def get_sdk() -> Bytez:
    """The Bytez client, created once on first use (so the service starts even without a key)."""
    global _sdk
    if not BYTEZ_API_KEY:
        raise NotConfiguredError("BYTEZ_API_KEY is not set")
    if _sdk is None:
        _sdk = Bytez(BYTEZ_API_KEY)
    return _sdk


def serialize_result(result: Any) -> Any:
    """Image models answer with raw bytes, which JSON cannot carry; everything else passes through."""
    if isinstance(result, (bytes, bytearray)):
        return {"base64": base64.b64encode(result).decode("ascii")}
    return result


def run_generation(prompt: str, model_id: str) -> Any:
    try:
        return serialize_result(get_sdk().model(model_id).run(prompt))
    except Exception as exc:
        log.exception("Image generation with %s failed", model_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The image could not be generated. Please try again in a moment."
        ) from exc


# ------------------------------------------------------------------ routes
@app.get("/")
def root():
    return {
        "message": "Image_Generator Backend",
        "endpoints": {"POST /generate": "Generate an image from a prompt", "GET /health": "Health check"},
        "models": ALLOWED_MODELS,
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "image-generator",
        "model_configured": bool(BYTEZ_API_KEY),
        "models": ALLOWED_MODELS,
    }


@app.post("/generate", response_model=GenerateImageResponse)
def generate_image(payload: GenerateImageRequest, request: Request):
    if not allow_request(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again in a minute.")

    prompt = payload.prompt.strip()
    if not prompt:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "prompt cannot be empty")
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"prompt is too long (max {MAX_PROMPT_LENGTH} characters)")
    if payload.model_id not in ALLOWED_MODELS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"model_id must be one of: {', '.join(ALLOWED_MODELS)}",
        )
    if not BYTEZ_API_KEY:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The image service is not configured: BYTEZ_API_KEY is missing."
        )

    return GenerateImageResponse(model_id=payload.model_id, result=run_generation(prompt, payload.model_id))


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
