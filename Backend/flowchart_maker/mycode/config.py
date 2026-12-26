"""Settings for the Flowchart Maker service, read from environment variables (.env)."""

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
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
MAX_QUERY_LENGTH = 2000

# Every chart is three model calls, so keep a lid on how many run at once.
RATE_LIMIT = max(0, _int("RATE_LIMIT", 5))  # requests per minute per client address; 0 switches it off
MAX_CONCURRENT_GENERATIONS = max(1, _int("MAX_CONCURRENT_GENERATIONS", 4))
MODEL_TIMEOUT_SECONDS = 120  # per model call
GENERATION_TIME_LIMIT_SECONDS = 240  # for all three calls together

# Charts are kept on disk so they can be viewed and downloaded again; old ones are removed.
# FLOWCHART_DIR is where: a folder the app may write to (set in the Dockerfile). When it cannot
# be written to, the service falls back to the system's temp folder (see main.writable_dir).
FLOWCHART_DIR = os.getenv("FLOWCHART_DIR", "").strip() or "generated_flowcharts"
FLOWCHART_TTL_HOURS = max(1, _int("FLOWCHART_TTL_HOURS", 24))
MAX_STORED_FLOWCHARTS = max(10, _int("MAX_STORED_FLOWCHARTS", 500))
