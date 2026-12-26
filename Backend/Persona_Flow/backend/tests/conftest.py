"""Shared test setup for Persona Flow.

The environment is pinned BEFORE any app module is imported: an in-memory
SQLite database and a dummy API key, so no real database or model is touched.
"""

import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update(
    {
        "DATABASE_URL_ONLINE": "sqlite://",  # in-memory, shared through a StaticPool
        "GEMINI_KEY": "test-gemini-key",
        "SECRET_KEY": "test-secret",
        "AUTH_REQUIRED": "false",
        "LOG_LEVEL": "WARNING",
    }
)

import pytest
from fastapi.testclient import TestClient
from jose import jwt

ALICE, MALLORY = "alice", "mallory"


@pytest.fixture()
def client():
    import main
    from database_persona import Base, SessionLocal, engine
    from models_user import Users

    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        db = SessionLocal()
        db.add_all([Users(username=ALICE, hashed_password="x"), Users(username=MALLORY, hashed_password="x")])
        db.commit()
        db.close()
        yield test_client
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def fake_chat(monkeypatch):
    """Replace the conversation model; returns a spy on what it was asked."""
    import main

    calls: list[dict] = []

    def fake(persona, context_text, user_message):
        calls.append(
            {
                "character": persona.character_name,
                "tone": persona.tone,
                "summary": persona.summary,
                "context": context_text,
                "message": user_message,
            }
        )
        return f"{persona.character_name}: of course!"

    monkeypatch.setattr(main, "run_character_chat", fake)
    return calls


@pytest.fixture()
def fake_summary(monkeypatch):
    import main

    monkeypatch.setattr(main, "generate_character_summary", lambda name, tone: f"{name} is very {tone}.")


def create_character(
    client, username=ALICE, mode="custom", name="Aster", tone="friendly", prompt="A cheerful explorer.", **kwargs
):
    data = {"username": username, "mode": mode, "character_name": name, "tone": tone}
    if prompt is not None:
        data["custom_prompt"] = prompt
    return client.post("/set_character/", data=data, **kwargs)


def token_for(username: str) -> dict:
    return {"Authorization": "Bearer " + jwt.encode({"sub": username}, "test-secret", algorithm="HS256")}
