"""Tests for Course Guidance. The agents, the model and the search engines are all replaced."""

import datetime
import json
import re

import main
import pytest
import research

from tests.conftest import client_post

NOTE = "This section could not be generated this time. Please try again."


# ------------------------------------------------------------------ routes
def test_root_and_health(client):
    assert "Curriculum" in client.get("/").json()["message"]
    assert client.get("/health").json() == {
        "status": "healthy",
        "service": "course-guidance",
        "model_configured": True,
        "search_configured": False,
        "generations_running": 0,
    }


def test_a_course_has_three_sections_in_order(client, generation):
    response = client_post(client, " Python for data analysis ")
    body = response.json()
    assert response.status_code == 200
    assert body["course"] == "Python for data analysis"
    assert (body["skills_analysis"], body["content"], body["quiz"]) == ("SKILLS ANALYSIS", "COURSE CONTENT", "QUIZ")
    assert body["complete"] is True
    assert datetime.datetime.fromisoformat(body["generated_at"])  # a real timestamp
    assert generation.inputs == [{"course": "Python for data analysis"}]  # the agents were told the subject


def test_what_was_finished_is_kept_when_a_later_step_fails(client, generation):
    generation.fail_at = 2
    body = client_post(client).json()
    assert body["quiz"] == NOTE and body["content"] == "COURSE CONTENT" and body["complete"] is False
    generation.fail_at = 1
    body = client_post(client).json()
    assert body["skills_analysis"] == "SKILLS ANALYSIS" and body["content"] == NOTE and body["complete"] is False


def test_nothing_produced_is_an_error_without_internals(client, generation):
    generation.fail_at = 0
    response = client_post(client)
    assert response.status_code == 502 and "could not be generated" in response.json()["detail"]
    assert "internal detail" not in response.text and "RuntimeError" not in response.text


def test_a_stuck_generation_is_cut_off(client, generation, monkeypatch):
    monkeypatch.setattr(main, "GENERATION_TIME_LIMIT_SECONDS", 0.05)
    generation.step_seconds = 0.5  # the first step alone outlasts the limit
    response = client_post(client)
    assert response.status_code == 504 and "too long" in response.json()["detail"]


def test_the_course_name_is_checked(client, generation, monkeypatch):
    monkeypatch.setattr(main, "build_crew", lambda course: pytest.fail("an invalid name must not start the agents"))
    for course in ("", "   ", "P", "x" * 121, "Learn {course}", "Drop <tables>\\now", "line\nbreak"):
        response = client_post(client, course)
        assert response.status_code == 400, course
    assert client.post("/generate/course", json={}).status_code == 422
    assert client.post("/generate/course", json={"course": ["not", "text"]}).status_code == 422


def test_unicode_and_punctuation_in_names_are_fine(client, generation):
    for course in ("मशीन लर्निंग", "C++ & C#", "Data/AI (advanced)"):
        assert client_post(client, course).json()["course"] == course


def test_the_service_starts_and_says_so_when_a_key_is_missing(client, generation, monkeypatch):
    monkeypatch.setattr(main, "GEMINI_KEY", "")
    monkeypatch.setattr(main, "_llm", None)
    response = client_post(client)
    assert response.status_code == 503 and "GEMINI_KEY" in response.json()["detail"]
    assert client.get("/health").json()["model_configured"] is False


def test_requests_are_rate_limited(client, generation, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    assert client_post(client).status_code == 200
    limited = client_post(client)
    assert limited.status_code == 429 and "Too many requests" in limited.json()["detail"]
    forwarded = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
    assert client_post(client, headers=forwarded).status_code == 200  # another visitor has their own allowance


def test_only_a_few_courses_are_made_at_once(client, generation):
    assert main._slots.acquire() and main._slots.acquire()  # both slots taken by "other" requests
    assert client.get("/health").json()["generations_running"] == 2
    response = client_post(client)
    assert response.status_code == 503 and "2 courses are already being generated" in response.json()["detail"]
    main._slots.release()
    main._slots.release()


def test_a_slot_is_freed_after_a_failed_generation(client, generation):
    generation.fail_at = 0
    assert client_post(client).status_code == 502
    assert client.get("/health").json()["generations_running"] == 0
    generation.fail_at = None
    assert client_post(client).status_code == 200


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def boom(course):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "build_crew", boom)
    response = client_post(client)
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}
    assert client.get("/health").json()["generations_running"] == 0


def test_cors_answers_the_browser_preflight(client):
    headers = {"Origin": "https://myaimitra.example", "Access-Control-Request-Method": "POST"}
    response = client.options("/generate/course", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] in ("*", "https://myaimitra.example")
    assert "POST" in response.headers["access-control-allow-methods"]


# ------------------------------------------------------------------ the crew (real crewAI objects, no calls made)
def test_every_request_gets_its_own_crew(monkeypatch):
    monkeypatch.setattr(main, "get_llm", lambda: main.LLM(model=f"gemini/{main.GEMINI_MODEL}", api_key="dummy-key"))
    first_crew, first_tasks = main.build_crew("Rust")
    second_crew, second_tasks = main.build_crew("Go")
    assert first_crew is not second_crew and first_tasks[0] is not second_tasks[0]
    assert [t.name for t in first_tasks] == ["skills_analysis", "course_content", "quiz"]
    assert first_tasks[1].context == [first_tasks[0]] and first_tasks[2].context == [
        first_tasks[1]
    ]  # each builds on the last
    assert first_crew.agents[0].goal.startswith("Design a world-class, industry-aligned curriculum for Rust")
    assert "Go" in second_crew.agents[0].goal and "{course}" not in first_crew.agents[0].goal
    for agent in first_crew.agents:
        (tool,) = agent.tools
        assert isinstance(tool, research.ResearchTool) and tool.name in (
            "skill_market_research",
            "learning_material_research",
            "assessment_research",
        )
        assert not agent.memory and agent.allow_delegation is False and agent.max_iter == 5
    assert "{course}" in first_tasks[0].description  # filled in by crewAI at kickoff
    for text in (main.SKILLS_TASK["description"], main.CONTENT_TASK["description"], main.QUIZ_TASK["expected_output"]):
        assert set(re.findall(r"\{(\w+)\}", text)) == {"course"}  # the only placeholder crewAI has to fill


def test_telemetry_stays_off():
    import os

    assert os.environ["CREWAI_DISABLE_TELEMETRY"] == "true"


# ------------------------------------------------------------------ research tools
class FakeSearch:
    asked: list = []
    replies: dict = {}
    instances: list = []

    def __init__(self, **kwargs):
        self.options = kwargs
        FakeSearch.instances.append(self)

    def invoke(self, payload):
        FakeSearch.asked.append(payload["query"])
        reply = FakeSearch.replies.get(payload["query"], "result")
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture()
def search(monkeypatch):
    FakeSearch.asked, FakeSearch.replies, FakeSearch.instances = [], {}, []
    monkeypatch.setattr(research, "TavilySearch", FakeSearch)
    return FakeSearch


def test_search_is_skipped_entirely_without_a_key(monkeypatch, search):
    monkeypatch.setattr(research, "TAVILY_KEY", "")
    assert research.web_search(["{course} tutorial"], "Rust") == ""
    assert FakeSearch.asked == []


def test_search_runs_every_query_and_keeps_the_prompts_small(monkeypatch, search):
    monkeypatch.setattr(research, "TAVILY_KEY", "tavily-key")
    year = datetime.datetime.now().year
    FakeSearch.replies["Rust tutorial"] = "x" * 5000
    FakeSearch.replies["Rust projects"] = ValueError("no results")
    text = research.web_search(["{course} tutorial", "{course} projects", "{course} guide {year}"], "Rust")
    assert FakeSearch.asked == ["Rust tutorial", "Rust projects", f"Rust guide {year}"]
    assert text == f"=== Rust tutorial ===\n{'x' * research.MAX_CHARS_PER_QUERY}\n\n=== Rust guide {year} ===\nresult"
    (client,) = FakeSearch.instances
    assert client.options == {"tavily_api_key": "tavily-key", "topic": "general", "max_results": research.MAX_RESULTS}


def test_nothing_found_is_reported_to_the_agent(monkeypatch, search):
    monkeypatch.setattr(research, "TAVILY_KEY", "tavily-key")
    FakeSearch.replies["Rust basics"] = "   "
    tool = research.ResearchTool(queries=["{course} basics"])
    assert tool._run("Rust") == research.UNAVAILABLE


def test_the_tool_combines_search_and_wikipedia(monkeypatch, search):
    monkeypatch.setattr(research, "TAVILY_KEY", "tavily-key")
    monkeypatch.setattr(
        research, "wikipedia_summary", lambda course: "\n\n=== Wikipedia ===\nRust is a systems language."
    )
    tool = research.ResearchTool(queries=["{course} basics"], with_wikipedia=True)
    assert tool._run(" Rust ") == "=== Rust basics ===\nresult\n\n=== Wikipedia ===\nRust is a systems language."
    assert research.ResearchTool()._run("   ") == "No subject was given."


def test_wikipedia_lookup_fails_softly(monkeypatch):
    class Wrapper:
        def __init__(self, **kwargs):
            pass

        def invoke(self, course):
            raise ConnectionError("wiki down")

    class Nothing(Wrapper):
        def invoke(self, course):
            return "No good Wikipedia Search Result was found with query:zxqw. Try another query."

    class Good(Wrapper):
        def invoke(self, course):
            return "y" * 5000

    for lookup, expected in (
        (Wrapper, ""),
        (Nothing, ""),
        (Good, f"\n\n=== Wikipedia ===\n{'y' * research.MAX_WIKI_CHARS}"),
    ):
        monkeypatch.setattr(research, "WikipediaQueryRun", lambda api_wrapper, lookup=lookup: lookup())
        assert research.wikipedia_summary("Rust") == expected


def test_the_model_sees_a_plain_function_schema():
    schema = research.ResearchInput.model_json_schema()
    assert json.loads(json.dumps(schema)) == {
        "properties": {"course": {"description": "The course subject to look up", "title": "Course", "type": "string"}},
        "required": ["course"],
        "title": "ResearchInput",
        "type": "object",
    }
