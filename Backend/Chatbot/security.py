"""Password hashing and login-token helpers."""

from datetime import UTC, datetime, timedelta

import bcrypt
from config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY
from jose import JWTError, jwt

# bcrypt only reads the first 72 bytes and newer versions reject longer input.
MAX_PASSWORD_BYTES = 72


def _bcrypt_key(password: str) -> bytes:
    # Cut on a UTF-8 character boundary so the remaining bytes stay valid.
    return password.encode("utf-8")[:MAX_PASSWORD_BYTES].decode("utf-8", "ignore").encode("utf-8")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_bcrypt_key(password), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(_bcrypt_key(password), hashed.encode("ascii"))
    except ValueError:  # malformed or unsupported hash
        return False


def create_access_token(username: str, expires_minutes: int | None = None) -> str:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=expires_minutes or ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": username, "iat": now, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> str | None:
    """Return the username a token was issued to, or None if it is invalid or expired."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) and subject else None
