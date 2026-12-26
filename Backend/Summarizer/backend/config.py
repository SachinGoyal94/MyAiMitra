"""Settings for the Summarizer service, read from environment variables (.env)."""

import os

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


def _bool(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


GEMINI_KEY = os.getenv("GEMINI_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "").strip()  # optional: the first transcript source tried
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
# Requests per minute per client address; 0 switches the limit off.
RATE_LIMIT = max(0, _int("RATE_LIMIT", 10))
# Set to true only for local use, to summarize pages on a private network.
ALLOW_PRIVATE_HOSTS = _bool("ALLOW_PRIVATE_HOSTS")

# The web page gives up on a request after 30 seconds, so everything must fit in that.
MODEL_TIMEOUT_SECONDS = 22
FETCH_TIMEOUT_SECONDS = 8
MAX_REDIRECTS = 5
MAX_URL_LENGTH = 2048
MAX_SUMMARY_CHARS = 12_000  # a summary sent back in for the blog step
MAX_PAGE_BYTES = 3_000_000
MAX_SOURCE_CHARS = 60_000  # what is handed to the model
