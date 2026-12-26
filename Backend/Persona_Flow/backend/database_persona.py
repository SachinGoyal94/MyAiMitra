"""Database engine and session factory for Persona Flow."""

import ssl

from config import DATABASE_URL
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

# Recycle connections before managed-database gateways drop idle ones.
POOL_RECYCLE_SECONDS = 1800


def create_db_engine(url: str):
    """Engine for the app database (shared with the Chatbot service).

    MySQL over PyMySQL (TiDB Cloud, Aiven, ...) always uses TLS and verifies the
    server certificate against the operating system's trusted CAs. SQLite is
    supported for local development and tests.
    """
    if not url:
        raise RuntimeError("DATABASE_URL_ONLINE is not set. Add it to the environment or to a .env file.")
    if url.startswith("sqlite"):
        kwargs = {}
        if make_url(url).database in (None, "", ":memory:"):
            # One shared connection keeps an in-memory database alive across threads.
            kwargs = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
        return create_engine(url, **kwargs)
    connect_args = {}
    if url.startswith("mysql+pymysql://"):
        connect_args["ssl"] = ssl.create_default_context()
    return create_engine(url, pool_pre_ping=True, pool_recycle=POOL_RECYCLE_SECONDS, connect_args=connect_args)


engine = create_db_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db() -> None:
    """Create tables that do not exist yet (existing tables are left untouched)."""
    Base.metadata.create_all(bind=engine)
