"""Shared test setup for Course Guidance: dummy keys, no model, no search."""

import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

os.environ.update(
    {
        "GEMINI_KEY": "test-gemini-key",
        "TAVILY_KEY": "",
        "RATE_LIMIT": "0",
        "LOG_LEVEL": "WARNING",
        "CREWAI_DISABLE_TELEMETRY": "true",
        "MAX_CONCURRENT_GENERATIONS": "2",
    }
)

import main
import pytest
from fastapi.testclient import TestClient


class FakeTask:
    def __init__(self):
        self.output = None


class FakeCrew:
    def __init__(self, state, tasks):
        self.state, self.tasks = state, tasks

    def kickoff(self, inputs):
        self.state.inputs.append(inputs)
        for index, task in enumerate(self.tasks):
            if self.state.fail_at == index:
                raise RuntimeError(f"model failure at step {index}: internal detail 77")
            time.sleep(self.state.step_seconds)
            task.output = SimpleNamespace(raw=self.state.texts[index])


@pytest.fixture(autouse=True)
def fresh_state():
    main._hits.clear()
    while main._slots.running:  # a test that failed midway must not block the next one
        main._slots.release()
    yield
    main._hits.clear()


@pytest.fixture()
def generation(monkeypatch):
    """Replace the agents. Set `fail_at` to the step that breaks (0, 1 or 2) before making a request."""
    state = SimpleNamespace(
        inputs=[], fail_at=None, step_seconds=0.0, texts=["SKILLS ANALYSIS", "COURSE CONTENT", "QUIZ"]
    )

    def build(course):
        tasks = [FakeTask() for _ in range(3)]
        return FakeCrew(state, tasks), tasks

    monkeypatch.setattr(main, "build_crew", build)
    return state


@pytest.fixture()
def client():
    return TestClient(main.app, raise_server_exceptions=False)


def client_post(test_client, course="Python", **kwargs):
    return test_client.post("/generate/course", json={"course": course}, **kwargs)
