"""End-to-end tests for Persona Flow on an in-memory database (no real DB, no model calls)."""

import auth

from tests.conftest import ALICE, MALLORY, create_character, token_for


def alice_id(client) -> int:
    return client.get(f"/get_user_id/{ALICE}").json()["user_id"]


def test_health(client):
    body = client.get("/health").json()
    assert body == {"status": "healthy", "service": "persona-microservice", "database": "up", "model_configured": True}


def test_get_user_id(client):
    body = client.get(f"/get_user_id/{ALICE}").json()
    assert body["username"] == ALICE and isinstance(body["user_id"], int)
    response = client.get("/get_user_id/nobody")
    assert response.status_code == 404 and response.json()["error"] == "User not found"


def test_custom_character_keeps_the_prompt_as_its_personality(client):
    body = create_character(client).json()
    assert body["success"] is True and body["character_name"] == "Aster" and body["tone"] == "friendly"
    characters = client.get(f"/user/{alice_id(client)}/characters").json()
    assert characters["total_characters"] == 1
    assert characters["characters"][0]["summary"] == "A cheerful explorer."
    assert characters["characters"][0]["mode"] == "custom"


def test_auto_character_gets_a_generated_personality(client, fake_summary, fake_chat):
    character_id = create_character(client, mode="auto", prompt=None, name="Nova", tone="calm").json()["character_id"]
    listed = client.get(f"/user/{alice_id(client)}/characters").json()["characters"][0]
    assert listed["summary"] == "Nova is very calm."
    # and the generated personality is what the character talks with
    client.post("/chat/", data={"user_id": alice_id(client), "persona_id": character_id, "user_message": "Hi"})
    assert fake_chat[-1]["summary"] == "Nova is very calm." and fake_chat[-1]["character"] == "Nova"


def test_character_input_is_validated(client):
    assert create_character(client, mode="wild").status_code == 400
    assert create_character(client, name="   ").status_code == 400
    assert create_character(client, name="x" * 101).status_code == 400
    assert create_character(client, mode="custom", prompt="   ").status_code == 400
    assert create_character(client, username="nobody").status_code == 404


def test_chat_replies_in_character_and_stores_both_sides_in_order(client, fake_chat):
    character_id = create_character(client).json()["character_id"]
    uid = alice_id(client)

    response = client.post(
        "/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": "  Where to next?  "}
    )
    assert response.json() == {
        "persona_id": character_id,
        "character_name": "Aster",
        "response": "Aster: of course!",
    }
    assert fake_chat[0]["message"] == "Where to next?"
    assert fake_chat[0]["summary"] == "A cheerful explorer."

    history = client.get(f"/history/{uid}/{character_id}").json()
    assert history["message_count"] == 2
    assert [(m["sender"], m["message"]) for m in history["messages"]] == [
        ("user", "Where to next?"),
        ("agent", "Aster: of course!"),
    ]


def test_chat_context_holds_only_the_most_recent_turns(client, fake_chat):
    character_id = create_character(client).json()["character_id"]
    uid = alice_id(client)
    for i in range(4):
        client.post(
            "/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": f"m{i}", "max_history": 2}
        )
    assert "m0" not in fake_chat[-1]["context"] and "m1" not in fake_chat[-1]["context"]
    assert fake_chat[-1]["context"].splitlines() == ["user: m2", "agent: Aster: of course!"]


def test_chat_rejects_bad_requests(client, fake_chat):
    uid = alice_id(client)
    character_id = create_character(client).json()["character_id"]
    empty = client.post("/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": "  "})
    assert empty.status_code == 400
    too_long = client.post("/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": "x" * 4001})
    assert too_long.status_code == 400
    # someone else's character
    other = client.post("/chat/", data={"user_id": uid + 1, "persona_id": character_id, "user_message": "hi"})
    assert other.status_code == 404
    assert client.get(f"/history/{uid + 1}/{character_id}").status_code == 404
    assert fake_chat == []  # the model was never called for rejected requests


def test_model_failure_is_reported_and_nothing_is_stored(client, monkeypatch):
    import main

    def boom(*_args):
        raise main.ModelError("The character could not answer")

    monkeypatch.setattr(main, "run_character_chat", boom)
    uid = alice_id(client)
    character_id = create_character(client).json()["character_id"]
    response = client.post("/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": "hi"})
    assert response.status_code == 502
    assert client.get(f"/history/{uid}/{character_id}").json()["message_count"] == 0


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    import main

    def boom(*_args, **_kwargs):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "require_user_id", boom)
    response = client.get(f"/get_user_id/{ALICE}")
    assert response.status_code == 500
    assert "secret internal detail" not in response.text
    assert response.json()["error"] == "Internal server error"


def test_listing_counts_messages_and_lists_newest_first(client, fake_chat):
    uid = alice_id(client)
    create_character(client, name="Old")
    second = create_character(client, name="New").json()["character_id"]
    for _ in range(2):
        client.post("/chat/", data={"user_id": uid, "persona_id": second, "user_message": "hi"})

    characters = client.get(f"/user/{uid}/characters").json()["characters"]
    assert [c["character_name"] for c in characters] == ["New", "Old"]
    assert [c["message_count"] for c in characters] == [4, 0]


def test_delete_character_removes_its_messages(client, fake_chat):
    uid = alice_id(client)
    character_id = create_character(client).json()["character_id"]
    client.post("/chat/", data={"user_id": uid, "persona_id": character_id, "user_message": "hi"})

    wrong_user = client.request("DELETE", f"/character/{character_id}", data={"user_id": uid + 1})
    assert wrong_user.status_code == 404
    response = client.request("DELETE", f"/character/{character_id}", data={"user_id": uid})
    assert response.json()["success"] is True and response.json()["deleted_persona_id"] == character_id
    assert client.get(f"/user/{uid}/characters").json()["total_characters"] == 0


def test_tokens_are_ignored_when_auth_is_not_required(client, fake_chat):
    assert create_character(client).status_code == 200
    headers = token_for(MALLORY)  # even another user's token changes nothing
    assert create_character(client, headers=headers).status_code == 200


def test_tokens_are_enforced_when_auth_is_required(client, fake_chat, monkeypatch):
    import main
    from database_persona import SessionLocal
    from models_persona import PersonaMessage

    uid = alice_id(client)  # resolved while tokens are still optional
    monkeypatch.setattr(auth, "AUTH_REQUIRED", True)
    alice, mallory = token_for(ALICE), token_for(MALLORY)

    assert client.get(f"/get_user_id/{ALICE}").status_code == 401  # no token
    assert client.get(f"/get_user_id/{ALICE}", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get(f"/get_user_id/{ALICE}", headers=mallory).status_code == 403  # someone else's
    assert client.get(f"/get_user_id/{ALICE}", headers=alice).status_code == 200
    assert client.get(f"/user/{uid}/characters", headers=mallory).status_code == 403
    assert create_character(client, headers=mallory).status_code == 403
    assert create_character(client, headers=alice).status_code == 200

    character_id = create_character(client, headers=alice).json()["character_id"]
    denied = client.post(
        "/chat/",
        data={"user_id": uid, "persona_id": character_id, "user_message": "hi"},
        headers=mallory,
    )
    assert denied.status_code == 403
    db = SessionLocal()
    assert db.query(PersonaMessage).count() == 0  # nothing was written or asked of the model
    db.close()
    assert main.AUTH_REQUIRED is False  # the default is untouched for other runs
