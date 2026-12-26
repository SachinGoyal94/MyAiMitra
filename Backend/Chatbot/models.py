from datetime import UTC, datetime

from database import Base
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (MySQL DATETIME columns store no time zone)."""
    return datetime.now(UTC).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(100), unique=True, index=True)
    hashed_password = Column(String(200))
    created_at = Column(DateTime, default=utcnow)


class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    # The composite index below already covers lookups by user_id; a separate
    # single-column index would be redundant.
    user_id = Column(Integer, ForeignKey("users.id"))
    question = Column(Text)
    answer = Column(Text)
    created_at = Column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_chat_history_user_created", "user_id", "created_at", "id"),)
