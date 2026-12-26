"""Shared test setup for the Chatbot service.

The environment is pinned BEFORE any app module is imported, so the tests use
an in-memory SQLite database and dummy API keys and never touch the real
database or call a model provider.
"""

import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update(
    {
        "DATABASE_URL_ONLINE": "sqlite://",  # in-memory, shared through a StaticPool
        "SECRET_KEY": "test-secret",
        "GEMINI_KEY": "test-gemini-key",
        "GROQ_KEY": "test-groq-key",
        "LOGIN_RATE_LIMIT": "0",
        "REGISTER_RATE_LIMIT": "0",
        "LOG_LEVEL": "WARNING",
    }
)

import pytest


@pytest.fixture()
def client():
    import main
    from database import Base, engine
    from fastapi.testclient import TestClient

    with TestClient(main.app) as test_client:  # entering runs the lifespan hook (init_db)
        yield test_client
    Base.metadata.drop_all(bind=engine)  # the next test's lifespan recreates empty tables


@pytest.fixture()
def fake_model(monkeypatch):
    """Replace the model call with a canned answer; returns a spy on the inputs."""
    import main

    calls: list[dict] = []

    def fake_invoke(chain, question, chat_history):
        calls.append({"engine": chain, "question": question, "history": list(chat_history)})
        return f"answer to '{question}'"

    monkeypatch.setattr(main, "get_chain", lambda engine: engine)
    monkeypatch.setattr(main, "invoke_with_history", fake_invoke)
    return calls


def register(client, username="alice", password="wonderland123"):
    return client.post("/register", json={"username": username, "password": password})


def login(client, username="alice", password="wonderland123"):
    response = client.post("/token", data={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    assert register(client).status_code == 200
    return login(client)
