"""Optional token authentication.

The Chatbot service issues login tokens (``POST /token``). When
``AUTH_REQUIRED=true`` every request must carry one in
``Authorization: Bearer <token>`` and may only act for the user it was issued
to. With ``AUTH_REQUIRED=false`` (the default, matching the current frontend)
tokens are ignored and ``user_id`` / ``username`` are trusted as sent.
"""

from config import ALGORITHM, AUTH_REQUIRED, SECRET_KEY
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt
from models_user import Users
from sqlalchemy.orm import Session


def token_username(request: Request) -> str | None:
    """Username encoded in the bearer token, or None when no token is sent."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    try:
        payload = jwt.decode(header[7:].strip(), SECRET_KEY or "not-configured", algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired login token") from exc
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid login token")
    return subject


def require_user_id(
    request: Request,
    db: Session,
    *,
    username: str | None = None,
    user_id: int | None = None,
) -> int | None:
    """Check who the caller is and return the user id the request applies to.

    Returns None when the referenced user does not exist (callers answer 404).
    Raises 401/403 when a token is required and does not allow the request.
    """
    if AUTH_REQUIRED:
        name = token_username(request)
        if name is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login required")
        user = db.query(Users).filter(Users.username == name).first()
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
        if (username is not None and username != name) or (user_id is not None and user_id != user.id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This token cannot act for another user")
        return user.id

    if username is None:
        return user_id
    user = db.query(Users).filter(Users.username == username).first()
    return user.id if user else None
