"""Tables owned by Persona Flow: characters (personas) and their messages."""

from datetime import UTC, datetime

from database_persona import Base
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import relationship


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (MySQL DATETIME columns store no time zone)."""
    return datetime.now(UTC).replace(tzinfo=None)


class PersonaFlow(Base):
    __tablename__ = "persona_flow"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    character_name = Column(String(100), nullable=False)
    mode = Column(String(10), nullable=False)  # 'auto' or 'custom'
    tone = Column(String(50), default="neutral", nullable=False)
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.current_timestamp(), nullable=False)

    messages = relationship("PersonaMessage", back_populates="persona", cascade="all, delete-orphan")

    __table_args__ = (Index("idx_user_created", "user_id", "created_at"),)


class PersonaMessage(Base):
    __tablename__ = "persona_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    persona_id = Column(Integer, ForeignKey("persona_flow.id", ondelete="CASCADE"), nullable=False, index=True)
    sender = Column(String(10), nullable=False)  # 'user' or 'agent'
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.current_timestamp(), nullable=False)

    persona = relationship("PersonaFlow", back_populates="messages")

    __table_args__ = (Index("idx_persona_created", "persona_id", "created_at"),)
