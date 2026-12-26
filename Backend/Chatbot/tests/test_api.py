"""End-to-end tests of the Chatbot API on an in-memory database (no real DB, no model calls)."""

import llm_chain

from tests.helpers import login, register


def test_health_reports_database_state(client):
    body = client.get("/health").json()
    assert body == {"status": "healthy", "service": "chatbot", "database": "up"}


def test_models_lists_exactly_what_ask_accepts(client):
    models = client.get("/models").json()["models"]
    assert models[0] == "gemini-3.1-flash-lite-preview"  # the page starts on the first one
    assert set(models) == set(llm_chain.available_models())
    assert "llama-3.1-8b-instant" not in models  # retired engines are not offered


def test_register_and_login(client):
    assert register(client, "alice", "wonderland123").status_code == 200
    assert login(client, "alice", "wonderland123")["Authorization"].startswith("Bearer ")


def test_register_rejects_invalid_input(client):
    assert register(client, "ab", "wonderland123").status_code == 400  # username too short
    assert register(client, "bad name!", "wonderland123").status_code == 400  # invalid characters
    assert register(client, "bob", "short").status_code == 400  # password too short
    assert register(client, "bob", "x" * 129).status_code == 400  # password too long


def test_register_rejects_duplicate_username(client):
    assert register(client, "carol").status_code == 200
    response = register(client, "carol")
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


def test_login_rejects_wrong_credentials(client):
    register(client, "dave")
    assert client.post("/token", data={"username": "dave", "password": "nope"}).status_code == 400
    assert client.post("/token", data={"username": "ghost", "password": "wonderland123"}).status_code == 400


def test_login_is_throttled_per_client(client, monkeypatch):
    import main

    register(client, "erin")
    monkeypatch.setattr(main.login_limiter, "limit", 2)
    main.login_limiter._hits.clear()
    for _ in range(2):
        assert client.post("/token", data={"username": "erin", "password": "wonderland123"}).status_code == 200
    assert client.post("/token", data={"username": "erin", "password": "wonderland123"}).status_code == 429


def test_protected_endpoints_require_a_valid_token(client):
    register(client)
    assert client.get("/history").status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert client.get("/history", headers=bad).status_code == 401
    assert client.post("/ask", json={"question": "hi", "engine": "x"}, headers=bad).status_code == 401


def test_ask_without_history_stores_the_answer(client, auth, fake_model):
    """Regression: use_history=false used to fail with an unbound variable."""
    body = client.post("/ask", json={"question": "hello", "engine": "m", "use_history": False}, headers=auth).json()
    assert body == {"answer": "answer to 'hello'", "used_history": False}
    assert fake_model[0]["history"] == []
    history = client.get("/history", headers=auth).json()
    assert len(history) == 1
    assert history[0]["question"] == "hello" and history[0]["answer"] == "answer to 'hello'"


def test_ask_passes_only_the_last_turns_in_chronological_order(client, auth, fake_model):
    for i in range(4):
        client.post("/ask", json={"question": f"q{i}", "engine": "m"}, headers=auth)
    client.post("/ask", json={"question": "q4", "engine": "m", "max_history": 2}, headers=auth)
    assert [turn["question"] for turn in fake_model[-1]["history"]] == ["q2", "q3"]
    assert all(turn["answer"] == f"answer to '{turn['question']}'" for turn in fake_model[-1]["history"])


def test_ask_validates_the_question(client, auth, fake_model):
    assert client.post("/ask", json={"question": "   ", "engine": "m"}, headers=auth).status_code == 400
    too_long = "x" * 4001
    assert client.post("/ask", json={"question": too_long, "engine": "m"}, headers=auth).status_code == 400


def test_ask_rejects_unknown_engine(client, auth):
    response = client.post("/ask", json={"question": "hi", "engine": "not-a-model"}, headers=auth)
    assert response.status_code == 400
    assert "Unknown engine" in response.json()["detail"]


def test_model_failure_returns_502_without_leaking_details_or_storing(client, auth, monkeypatch):
    import main

    def boom(*_args):
        raise RuntimeError("provider down: internal detail 123")

    monkeypatch.setattr(main, "get_chain", lambda engine: engine)
    monkeypatch.setattr(main, "invoke_with_history", boom)
    response = client.post("/ask", json={"question": "hi", "engine": "m"}, headers=auth)
    assert response.status_code == 502
    assert "internal detail" not in response.text
    assert client.get("/history/count", headers=auth).json() == {"count": 0}


def test_history_listing_pagination_and_delete(client, auth, fake_model):
    for i in range(3):
        client.post("/ask", json={"question": f"q{i}", "engine": "m"}, headers=auth)

    listing = client.get("/history", headers=auth).json()
    assert [chat["question"] for chat in listing] == ["q2", "q1", "q0"]  # newest first
    assert client.get("/history/count", headers=auth).json() == {"count": 3}

    page = client.get("/history", params={"limit": 2, "offset": 1}, headers=auth).json()
    assert [chat["question"] for chat in page] == ["q1", "q0"]

    oldest = listing[-1]["id"]
    assert client.delete(f"/history/{oldest}", headers=auth).status_code == 200
    assert client.delete(f"/history/{oldest}", headers=auth).status_code == 404
    assert client.get("/history/count", headers=auth).json() == {"count": 2}

    assert client.delete("/history", headers=auth).status_code == 200
    assert client.get("/history/count", headers=auth).json() == {"count": 0}


def test_history_is_isolated_between_users(client, auth, fake_model):
    register(client, "mallory")
    other = login(client, "mallory")
    client.post("/ask", json={"question": "private", "engine": "m"}, headers=auth)

    assert client.get("/history", headers=other).json() == []
    owner_chat = client.get("/history", headers=auth).json()[0]["id"]
    assert client.delete(f"/history/{owner_chat}", headers=other).status_code == 404
    assert client.get("/history/count", headers=auth).json() == {"count": 1}


def test_model_registry_contains_the_frontend_default():
    import pytest
    from llm_chain import UnknownModelError, available_models, get_chain

    models = available_models()
    assert "gemini-3.1-flash-lite-preview" in models  # sent by the page when no model is picked
    assert "gemini-2.5-flash-lite" in models
    assert "llama-3.1-8b-instant" not in models  # retired by the provider
    with pytest.raises(UnknownModelError):
        get_chain("llama-3.1-8b-instant")
    assert hasattr(get_chain("openai/gpt-oss-20b"), "invoke")  # builds offline with a dummy key


def test_rate_limit_uses_the_forwarded_visitor_ip(client, monkeypatch):
    import main

    register(client, "frank")
    monkeypatch.setattr(main.login_limiter, "limit", 1)
    main.login_limiter._hits.clear()
    data = {"username": "frank", "password": "wonderland123"}
    visitor_a = {"X-Forwarded-For": "203.0.113.7"}
    visitor_b = {"X-Forwarded-For": "203.0.113.8, 10.0.0.1"}

    assert client.post("/token", data=data, headers=visitor_a).status_code == 200
    assert client.post("/token", data=data, headers=visitor_b).status_code == 200  # another visitor
    assert client.post("/token", data=data, headers=visitor_a).status_code == 429  # same one again
