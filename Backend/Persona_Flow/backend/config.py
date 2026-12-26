"""Environment-driven settings for the Persona Flow service.

Values come from real environment variables (Hugging Face Space settings) or
from a ``.env`` file in this folder or any parent folder.
"""

import hashlib
import logging
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL_ONLINE", "").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
# "*" keeps the page calling this API directly from any origin; set a comma
# separated list of origins (e.g. "https://myaimitra.com") to lock it down.
CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]

GEMINI_KEY = os.getenv("GEMINI_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()

# true  -> every request must carry a login token (Authorization: Bearer ...),
#         and may only act for the user it was issued to.
# false -> user_id / username are trusted as sent (how the current frontend works).
AUTH_REQUIRED = os.getenv("AUTH_REQUIRED", "").strip().lower() in ("1", "true", "yes")

MAX_MESSAGE_LENGTH = 4000
MAX_HISTORY_TURNS = 50

ALGORITHM = "HS256"


def _resolve_secret_key() -> str:
    """Secret used to verify login tokens issued by the Chatbot service.

    Must match the Chatbot's SECRET_KEY. When it is missing we derive it from
    the Gemini key exactly like the Chatbot does, so both services agree.
    """
    explicit = os.getenv("SECRET_KEY", "").strip()
    if explicit:
        return explicit
    if GEMINI_KEY:
        logging.getLogger(__name__).warning(
            "SECRET_KEY is not set; deriving the token secret from GEMINI_KEY. Set SECRET_KEY explicitly."
        )
        return hashlib.sha256(f"myaimitra-jwt::{GEMINI_KEY}".encode()).hexdigest()
    return ""


SECRET_KEY = _resolve_secret_key()
