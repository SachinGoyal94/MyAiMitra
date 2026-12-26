"""Environment-driven settings for the Chatbot service.

Values come from real environment variables (Azure App Service / Hugging Face
Space settings) or from a ``.env`` file in this folder or any parent folder.
"""

import hashlib
import logging
import os
import secrets

from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int, lo: int = 0, hi: int = 10**9) -> int:
    try:
        return max(lo, min(hi, int(os.getenv(name, default))))
    except (TypeError, ValueError):
        return default


def _csv_env(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DATABASE_URL = os.getenv("DATABASE_URL_ONLINE", "").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
# "*" keeps the browser calling this API directly from any origin; set a comma
# separated list of origins (e.g. "https://myaimitra.com") to lock it down.
CORS_ORIGINS = _csv_env("CORS_ORIGINS", "*")

ACCESS_TOKEN_EXPIRE_MINUTES = _int_env("ACCESS_TOKEN_EXPIRE_MINUTES", 60, 1, 24 * 60)
# Attempts per minute per client IP; 0 disables the limit.
LOGIN_RATE_LIMIT = _int_env("LOGIN_RATE_LIMIT", 30)
REGISTER_RATE_LIMIT = _int_env("REGISTER_RATE_LIMIT", 10)

MAX_QUESTION_LENGTH = _int_env("MAX_QUESTION_LENGTH", 4000, 100, 20000)
MAX_HISTORY_TURNS = 50

# Local Ollama models only work where an Ollama server is reachable.
OLLAMA_ENABLED = os.getenv("OLLAMA_ENABLED", "").strip().lower() in ("1", "true", "yes")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "").strip() or None

GEMINI_KEY = os.getenv("GEMINI_KEY", "").strip()
GROQ_KEY = (os.getenv("GROQ_KEY") or os.getenv("GROQ_API_KEY") or "").strip()

ALGORITHM = "HS256"


def _resolve_secret_key() -> str:
    """Secret used to sign login tokens.

    ``SECRET_KEY`` is the intended source. When it is missing we derive a
    stable secret from an API key instead of falling back to a public constant,
    so tokens stay valid across workers and restarts without being guessable.
    """
    explicit = os.getenv("SECRET_KEY", "").strip()
    if explicit:
        return explicit
    for fallback in ("GEMINI_KEY", "GROQ_KEY"):
        value = os.environ.get(fallback, "").strip()
        if value:
            logging.getLogger(__name__).warning(
                "SECRET_KEY is not set; deriving the token secret from %s. Set SECRET_KEY explicitly.",
                fallback,
            )
            return hashlib.sha256(f"myaimitra-jwt::{value}".encode()).hexdigest()
    logging.getLogger(__name__).error(
        "SECRET_KEY is not set and no API key exists to derive it from; tokens will not survive restarts."
    )
    return secrets.token_hex(32)


SECRET_KEY = _resolve_secret_key()
