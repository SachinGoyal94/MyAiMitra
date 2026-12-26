"""Settings for the Course Guidance service, read from environment variables (.env)."""

import os

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


GEMINI_KEY = os.getenv("GEMINI_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()
TAVILY_KEY = (
    os.getenv("TAVILY_KEY") or os.getenv("TAVILY_API_KEY") or ""
).strip()  # optional: without it the agents work from memory
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
# A course takes minutes and several model calls to prepare, so both limits are low.
RATE_LIMIT = max(0, _int("RATE_LIMIT", 3))  # requests per minute per client address; 0 switches it off
MAX_CONCURRENT_GENERATIONS = max(1, _int("MAX_CONCURRENT_GENERATIONS", 2))
MAX_COURSE_LENGTH = 120

MODEL_TIMEOUT_SECONDS = 240  # per model call
# The web page gives up after 10 minutes; stop a little before that.
GENERATION_TIME_LIMIT_SECONDS = 540
