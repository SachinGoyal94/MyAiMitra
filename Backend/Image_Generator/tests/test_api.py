"""Tests for the Image Generator. The provider (Bytez) is never contacted."""

import base64

import main

from tests.conftest import DEFAULT_MODEL, FakeSdk, generate


def test_root_and_health(client):
    assert client.get("/").json()["models"] == [DEFAULT_MODEL]
    assert client.get("/health").json() == {
        "status": "healthy",
        "service": "image-generator",
        "model_configured": True,
        "models": [DEFAULT_MODEL],
    }


def test_image_bytes_are_sent_as_base64_and_the_client_is_reused(client, provider):
    first = generate(client, "  a red kite over a harbour  ").json()
    second = generate(client).json()
    assert (
        first
        == second
        == {
            "model_id": DEFAULT_MODEL,
            "result": {"base64": base64.b64encode(b"\x89PNG image bytes").decode("ascii")},
        }
    )
    assert FakeSdk.calls == [(DEFAULT_MODEL, "a red kite over a harbour")] * 2
    (sdk,) = FakeSdk.instances  # one client for the whole process, made on first use
    assert sdk.api_key == "test-bytez-key"


def test_other_result_shapes_pass_through(client, provider):
    FakeSdk.reply = {"output": "already json", "status": "succeeded"}
    assert generate(client).json()["result"] == {"output": "already json", "status": "succeeded"}
    FakeSdk.reply = bytearray(b"raw")
    assert generate(client).json()["result"] == {"base64": base64.b64encode(b"raw").decode("ascii")}


def test_only_allowed_models_may_be_used(client, provider, monkeypatch):
    monkeypatch.setattr(main, "ALLOWED_MODELS", [DEFAULT_MODEL, "vendor/other-model"])
    body = {"prompt": "a lighthouse", "model_id": "somebody/expensive-model"}
    response = client.post("/generate", json=body)
    assert response.status_code == 400
    assert response.json()["detail"] == f"model_id must be one of: {DEFAULT_MODEL}, vendor/other-model"
    assert FakeSdk.calls == []  # nothing was asked of the provider

    allowed = client.post("/generate", json={**body, "model_id": "vendor/other-model"})
    assert allowed.status_code == 200 and allowed.json()["model_id"] == "vendor/other-model"
    assert [model for model, _ in FakeSdk.calls] == ["vendor/other-model"]


def test_the_prompt_is_checked(client, provider):
    assert generate(client, "   ").status_code == 400
    assert generate(client, "x" * 1001).status_code == 400
    assert client.post("/generate", json={}).status_code == 422
    assert FakeSdk.calls == []


def test_the_service_starts_and_says_so_when_a_key_is_missing(client, provider, monkeypatch):
    monkeypatch.setattr(main, "BYTEZ_API_KEY", "")
    monkeypatch.setattr(main, "_sdk", None)
    response = generate(client)
    assert response.status_code == 503 and "BYTEZ_API_KEY" in response.json()["detail"]
    assert client.get("/health").json()["model_configured"] is False
    assert FakeSdk.instances == []  # no client is made without a key


def test_provider_failures_are_reported_without_internals(client, provider):
    FakeSdk.reply = RuntimeError("Key rejected: sk-live-1234 for account 99")
    response = generate(client)
    assert (
        response.status_code == 502
        and response.json()["detail"] == "The image could not be generated. Please try again in a moment."
    )
    assert "sk-live" not in response.text


def test_requests_are_rate_limited(client, provider, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    assert generate(client).status_code == 200
    limited = generate(client)
    assert limited.status_code == 429 and "Too many requests" in limited.json()["detail"]
    forwarded = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
    assert generate(client, headers=forwarded).status_code == 200  # another visitor has their own allowance


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def boom(key, limit=None, window_seconds=60.0):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "allow_request", boom)
    response = generate(client)
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}
