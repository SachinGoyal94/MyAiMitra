"""Shared test setup for Flowchart Maker: dummy key, no model, charts stored in a temporary folder."""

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
        "RATE_LIMIT": "0",
        "LOG_LEVEL": "WARNING",
        "CREWAI_DISABLE_TELEMETRY": "true",
        "MAX_CONCURRENT_GENERATIONS": "4",
    }
)

import main
import pytest
from fastapi.testclient import TestClient

CODE = """def check_age(age):
    # Decide what the person may drive
    if age > 24:
        result = "may drive an HMV"
    elif age > 18:
        result = "may drive an LMV"
    else:
        result = "may not drive"
    return result
"""


class FakeTask:
    output = None


class FakeCrew:
    def __init__(self, state, task):
        self.state, self.task = state, task

    def kickoff(self, inputs):
        self.state.inputs.append(inputs)
        time.sleep(self.state.delay)
        if self.state.error:
            raise self.state.error
        self.task.output = SimpleNamespace(raw=self.state.answer)


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    """Charts go to a temporary folder; no test leaves state behind for the next one."""
    monkeypatch.setattr(main, "OUTPUT_DIR", tmp_path / "charts")
    main._hits.clear()
    while main._slots.running:
        main._slots.release()
    yield
    main._hits.clear()


@pytest.fixture()
def generation(monkeypatch):
    """Replace the agents. `answer` is what the last agent writes; `error` makes the crew fail."""
    state = SimpleNamespace(answer=f"Here is the code:\n```python\n{CODE}```\n", error=None, inputs=[], delay=0.0)

    def build(query):
        task = FakeTask()
        return FakeCrew(state, task), task

    monkeypatch.setattr(main, "build_crew", build)
    return state


@pytest.fixture()
def client():
    return TestClient(main.app, raise_server_exceptions=False)


def generate(test_client, query="who may drive what", **kwargs):
    return test_client.post("/generate", json={"query": query}, **kwargs)
