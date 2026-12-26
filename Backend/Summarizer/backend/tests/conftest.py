"""Shared test setup for the Summarizer: dummy API key, no network, no model."""

import json
import os
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update(
    {
        "GEMINI_KEY": "test-gemini-key",
        "RAPIDAPI_KEY": "",
        "RATE_LIMIT": "0",
        "LOG_LEVEL": "WARNING",
        "ALLOW_PRIVATE_HOSTS": "",
    }
)

import main
import pytest
import requests
import sources
import writing
from fastapi.testclient import TestClient

HTML = {"Content-Type": "text/html; charset=utf-8"}
PAGE = b"""<!doctype html><html><head><title>T</title><style>p{color:red}</style>
<script>var ignored = "script text";</script></head><body><nav>Home About</nav>
<main><h1>Fusion milestone</h1><p>A reactor sustained a plasma for &nbsp; 30 seconds.  This is the main article text.</p></main>
<footer>(c) 2026</footer></body></html>"""


class FakeResponse:
    def __init__(self, status_code=200, body=b"", headers=None):
        self.status_code = status_code
        self.content = body
        self.headers = headers or {}
        # where the socket "connected" to; tests may point this at a private address
        self.raw = SimpleNamespace(
            _connection=SimpleNamespace(sock=SimpleNamespace(getpeername=lambda: ("93.184.216.34", 443)))
        )

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def iter_content(self, chunk_size=1):
        for start in range(0, len(self.content), chunk_size):
            yield self.content[start : start + chunk_size]

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Error")


class FakeWeb:
    """Answers requests.get from a scripted list; records what was asked for."""

    def __init__(self):
        self.asked = []
        self.script = []

    def then(self, *responses):
        self.script.extend(responses)
        return self

    def get(self, url, **kwargs):
        self.asked.append((url, kwargs))
        response = self.script.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeTranscriptApi:
    """Stands in for youtube_transcript_api.YouTubeTranscriptApi."""

    calls: list = []
    instances: list = []
    failure = None

    def __init__(self, http_client=None):
        self.http_client = http_client
        FakeTranscriptApi.instances.append(self)

    def fetch(self, video_id, languages=("en",)):
        FakeTranscriptApi.calls.append((video_id, list(languages)))
        if FakeTranscriptApi.failure:
            raise FakeTranscriptApi.failure
        return [SimpleNamespace(text="Hello"), SimpleNamespace(text="world")]


@pytest.fixture(autouse=True)
def fresh_state():
    main._hits.clear()
    FakeTranscriptApi.calls, FakeTranscriptApi.instances = [], []
    FakeTranscriptApi.failure = None
    yield
    main._hits.clear()


@pytest.fixture()
def client():
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture()
def dns(monkeypatch):
    """Resolve a fixed set of names; anything else is 'unknown host'."""
    hosts = {
        "example.com": "93.184.216.34",
        "www.example.com": "93.184.216.34",
        "intranet.test": "10.1.2.3",
        "metadata.test": "169.254.169.254",
    }

    def getaddrinfo(host, *args, **kwargs):
        try:
            ip = hosts[host]
        except KeyError as exc:
            raise socket.gaierror(8, "Name or service not known") from exc
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr(sources.socket, "getaddrinfo", getaddrinfo)


@pytest.fixture()
def web(monkeypatch):
    fake = FakeWeb()
    monkeypatch.setattr(sources.requests, "get", fake.get)
    return fake


@pytest.fixture()
def youtube(monkeypatch):
    monkeypatch.setattr(sources, "YouTubeTranscriptApi", FakeTranscriptApi)
    return FakeTranscriptApi


@pytest.fixture()
def no_model(monkeypatch):
    """Replace the model call; returns a list of the prompts it was given."""
    prompts = []
    monkeypatch.setattr(writing, "complete", lambda prompt: prompts.append(prompt) or "MODEL ANSWER")
    return prompts


def failure(function, *args, **kwargs) -> str:
    with pytest.raises((sources.SourceError, writing.ModelError)) as info:
        function(*args, **kwargs)
    return str(info.value)
