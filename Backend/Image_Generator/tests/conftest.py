"""Shared test setup for the Image Generator: dummy key, no request to the provider."""

import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update({"BYTEZ_API_KEY": "test-bytez-key", "RATE_LIMIT": "0", "LOG_LEVEL": "WARNING"})

import main
import pytest
from fastapi.testclient import TestClient

DEFAULT_MODEL = "stabilityai/stable-diffusion-xl-base-1.0"


class FakeModel:
    def __init__(self, model_id, calls, reply):
        self.model_id, self.calls, self.reply = model_id, calls, reply

    def run(self, prompt):
        self.calls.append((self.model_id, prompt))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeSdk:
    """Stands in for bytez.Bytez."""

    instances: list = []
    calls: list = []
    reply = b"\x89PNG image bytes"

    def __init__(self, api_key):
        self.api_key = api_key
        FakeSdk.instances.append(self)

    def model(self, model_id):
        return FakeModel(model_id, FakeSdk.calls, FakeSdk.reply)


@pytest.fixture(autouse=True)
def fresh_state():
    main._hits.clear()
    FakeSdk.instances, FakeSdk.calls = [], []
    FakeSdk.reply = b"\x89PNG image bytes"
    yield
    main._hits.clear()


@pytest.fixture()
def provider(monkeypatch):
    monkeypatch.setattr(main, "Bytez", FakeSdk)
    return FakeSdk


@pytest.fixture()
def client():
    return TestClient(main.app, raise_server_exceptions=False)


def generate(test_client, prompt="a red kite over a harbour", **kwargs):
    return test_client.post("/generate", json={"prompt": prompt}, **kwargs)
