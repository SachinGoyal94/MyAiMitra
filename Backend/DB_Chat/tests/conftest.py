"""Shared test setup for Database Speaks: dummy API key, no database, no network."""

import os
import socket
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update({"GEMINI_KEY": "test-gemini-key", "RATE_LIMIT": "0", "LOG_LEVEL": "WARNING"})

import main
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh_rate_limit_window():
    main._hits.clear()
    yield
    main._hits.clear()


@pytest.fixture()
def client():
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture()
def dns(monkeypatch):
    """Resolve a fixed set of names; anything else is 'unknown host'."""
    hosts = {
        "db.example.com": "93.184.216.34",
        "localhost": "127.0.0.1",
        "internal.test": "10.0.0.5",
        "metadata.test": "169.254.169.254",
        "v6.test": "2606:4700:4700::1111",
    }

    def getaddrinfo(host, *args, **kwargs):
        try:
            ip = hosts[host]
        except KeyError as exc:
            raise socket.gaierror(8, "Name or service not known") from exc
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr(main.socket, "getaddrinfo", getaddrinfo)


def payload(**overrides):
    body = {
        "query": "how many users?",
        "mysql_host": "db.example.com",
        "mysql_user": "reader",
        "mysql_password": "secret",
        "mysql_db": "shop",
        "mysql_port": "3306",
    }
    body.update(overrides)
    return body


class FakeDatabase:
    """Stands in for the SQLDatabase the agent works on."""

    def __init__(self):
        self.disposed = 0

    @property
    def _engine(self):
        return self

    def dispose(self):
        self.disposed += 1
