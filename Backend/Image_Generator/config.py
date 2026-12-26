"""Settings for the Image Generator service, read from environment variables (.env)."""

import os

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


BYTEZ_API_KEY = os.getenv("BYTEZ_API_KEY", "").strip()
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
MAX_PROMPT_LENGTH = 1000
# Every image is paid for with the server's key, so only the models named here may be used
# (IMAGE_MODELS holds a comma-separated list) and each client gets a few requests a minute.
DEFAULT_MODEL_ID = "stabilityai/stable-diffusion-xl-base-1.0"
ALLOWED_MODELS = [item.strip() for item in os.getenv("IMAGE_MODELS", DEFAULT_MODEL_ID).split(",") if item.strip()] or [
    DEFAULT_MODEL_ID
]
RATE_LIMIT = max(0, _int("RATE_LIMIT", 5))  # requests per minute per client address; 0 switches it off
