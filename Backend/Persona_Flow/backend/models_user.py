"""Read-only view of the account table.

The Chatbot service owns registrations and passwords; Persona Flow only looks
users up by username. The columns mirror the Chatbot's definition (including
created_at) so that either service can create the table first on an empty
database without breaking the other one.
"""

from database_persona import Base
from models_persona import utcnow
from sqlalchemy import Column, DateTime, Integer, String


class Users(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False)
    hashed_password = Column(String(200))
    created_at = Column(DateTime, default=utcnow)
