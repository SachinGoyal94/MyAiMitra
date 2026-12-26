"""Tests for Flowchart Maker. The agents are replaced; the chart really is drawn and written to disk."""

import os
import re
import time

import main

from tests.conftest import CODE, generate

VALID_ID = "fc_0123456789ab"


# ------------------------------------------------------------------ reading the agents' answer
def test_the_last_fenced_block_is_the_code():
    text = "spec ...\n```python\nfirst = 1\n```\nmore talk\n```python\ndef f(x):\n    return x\n```\nthanks"
    assert main.extract_python_code(text) == "def f(x):\n    return x"
    assert main.extract_python_code("```py\nvalue = 1\n```") == "value = 1"
    assert main.extract_python_code("```\ndef g():\n    pass\n```") == "def g():\n    pass"


def test_unfenced_answers_are_still_usable():
    assert (
        main.extract_python_code("Here you go:\ndef h(n):\n    if n:\n        return 1\n")
        == "def h(n):\n    if n:\n        return 1"
    )
    assert main.extract_python_code("  just text  ") == "just text"
    assert main.extract_python_code("") == ""


# ------------------------------------------------------------------ routes
def test_root_and_health(client):
    body = client.get("/").json()
    assert body["message"] == "Flowchart Generator API" and set(body["endpoints"]) == {
        "POST /generate",
        "GET /flowchart/{flowchart_id}",
        "GET /download/{flowchart_id}",
        "GET /health",
    }
    health = client.get("/health").json()
    assert health["status"] == "healthy" and health["service"] == "flowchart-maker"
    assert health["model_configured"] is True and health["generations_running"] == 0


def test_a_chart_is_generated_stored_and_downloadable(client, generation):
    response = generate(client, "  if a user is older than 18 they may drive  ")
    body = response.json()
    assert response.status_code == 200 and body["success"] is True
    assert re.fullmatch(r"fc_[0-9a-f]{12}", body["flowchart_id"])
    assert body["html_url"] == f"/flowchart/{body['flowchart_id']}"
    assert body["download_url"] == f"/download/{body['flowchart_id']}"
    assert body["generated_code"] == CODE.strip()
    assert body["flowchart_definition"].startswith("st") and "->" in body["flowchart_definition"]
    assert generation.inputs == [{"query": "if a user is older than 18 they may drive"}]
    assert (main.OUTPUT_DIR / f"{body['flowchart_id']}.html").is_file()

    page = client.get(body["html_url"])
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "flowchart.min.js" in page.text and "may drive an HMV" in page.text

    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert f'filename="flowchart_{body["flowchart_id"]}.html"' in download.headers["content-disposition"]
    assert download.content == page.content


def test_what_the_model_wrote_cannot_add_script_to_the_page(client, generation):
    sneaky = CODE.replace('"may drive an HMV"', '"a </textarea><script>alert(1)</script> b"')
    generation.answer = f"```python\n{sneaky}```"
    body = generate(client).json()
    page = client.get(body["html_url"]).text
    assert "</textarea><script>alert(1)</script>" not in page
    assert "&lt;/textarea&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in page  # shown as text, never run


def test_code_that_is_not_python_is_a_readable_error(client, generation):
    generation.answer = "```python\ndef broken(:\n    pass\n```"
    response = generate(client)
    assert response.status_code == 502 and "could not be turned into a flowchart" in response.json()["detail"]
    assert not list(main.OUTPUT_DIR.glob("*.html"))  # nothing half-made is left behind


def test_an_empty_answer_is_an_error(client, generation):
    generation.answer = "   "
    response = generate(client)
    assert response.status_code == 502 and "could not be generated" in response.json()["detail"]


def test_a_model_failure_is_reported_without_internals(client, generation):
    generation.error = RuntimeError("provider said: secret detail 55")
    response = generate(client)
    assert (
        response.status_code == 502
        and response.json()["detail"] == "The flowchart could not be generated. Please try again."
    )
    assert "secret detail" not in response.text


def test_a_stuck_generation_is_cut_off(client, generation, monkeypatch):
    monkeypatch.setattr(main, "GENERATION_TIME_LIMIT_SECONDS", 0.05)
    generation.delay = 0.5
    response = generate(client)
    assert response.status_code == 504 and "too long" in response.json()["detail"]


def test_the_query_is_checked(client, generation):
    assert generate(client, "   ").status_code == 400
    assert generate(client, "x" * 2001).status_code == 400
    assert client.post("/generate", json={}).status_code == 422
    assert generation.inputs == []


def test_the_service_starts_and_says_so_when_a_key_is_missing(client, generation, monkeypatch):
    monkeypatch.setattr(main, "GEMINI_KEY", "")
    monkeypatch.setattr(main, "_llm", None)
    response = generate(client)
    assert response.status_code == 503 and "GEMINI_KEY" in response.json()["detail"]
    assert client.get("/health").json()["model_configured"] is False


def test_requests_are_rate_limited(client, generation, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    assert generate(client).status_code == 200
    limited = generate(client)
    assert limited.status_code == 429 and "Too many requests" in limited.json()["detail"]


def test_only_a_few_charts_are_made_at_once(client, generation):
    for _ in range(4):
        assert main._slots.acquire()
    assert client.get("/health").json()["generations_running"] == 4
    response = generate(client)
    assert response.status_code == 503 and "4 flowcharts are already being generated" in response.json()["detail"]
    for _ in range(4):
        main._slots.release()


def test_a_slot_is_freed_after_a_failure(client, generation):
    generation.error = RuntimeError("boom")
    assert generate(client).status_code == 502
    assert client.get("/health").json()["generations_running"] == 0


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def boom(key, limit=None, window_seconds=60.0):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "allow_request", boom)  # breaks before the generation step
    response = generate(client)
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}


# ------------------------------------------------------------------ stored charts
def test_only_real_ids_reach_the_disk(client, monkeypatch, tmp_path):
    outside = tmp_path / "main.py"
    outside.write_text("print('private')", encoding="utf-8")
    monkeypatch.setattr(main, "OUTPUT_DIR", tmp_path)  # the "chart folder" is where the private file lies
    # plain "../" forms are normalised away by the HTTP client before they are sent, so only the
    # encoded ones reach the server as they look here
    for bad_id in (
        "..%2f..%2fmain",
        "..%5c..%5cmain.py",
        "%2e%2e%2fmain.py",
        "fc_123",
        "fc_ABCDEF012345",
        "fc_0123456789ab.html",
    ):
        assert client.get(f"/flowchart/{bad_id}").status_code == 404, bad_id
        assert client.get(f"/download/{bad_id}").status_code == 404, bad_id
    assert client.get(f"/flowchart/{VALID_ID}").status_code == 404  # well-formed, but never generated
    assert client.get(f"/download/{VALID_ID}").status_code == 404
    assert outside.read_text(encoding="utf-8") == "print('private')"  # and still where it was


def test_old_charts_are_removed_and_new_ones_kept(client, generation, monkeypatch):
    monkeypatch.setattr(main, "MAX_STORED_FLOWCHARTS", 3)
    main.OUTPUT_DIR.mkdir()
    now = time.time()
    ages = {
        "fc_a00000000001": 30,
        "fc_a00000000002": 30,
        "fc_b00000000001": 2,
        "fc_b00000000002": 1,
        "fc_b00000000003": 0.1,
    }
    for chart_id, age in ages.items():
        path = main.OUTPUT_DIR / f"{chart_id}.html"
        path.write_text("old", encoding="utf-8")
        os.utime(path, (now - age * 3600, now - age * 3600))
    (main.OUTPUT_DIR / "notes.txt").write_text("unrelated", encoding="utf-8")

    new_id = generate(client).json()["flowchart_id"]  # tidies up afterwards
    kept = sorted(path.name for path in main.OUTPUT_DIR.iterdir())
    # the two 30-hour-old charts are past the 24-hour limit; the 2-hour-old one is past the 3-chart limit
    assert kept == sorted([f"{new_id}.html", "fc_b00000000002.html", "fc_b00000000003.html", "notes.txt"])


def test_a_chart_that_cannot_be_saved_is_a_readable_error(client, generation, monkeypatch, tmp_path):
    not_a_folder = tmp_path / "occupied.txt"
    not_a_folder.write_text("a file where a folder should be", encoding="utf-8")
    monkeypatch.setattr(main, "OUTPUT_DIR", not_a_folder / "charts")
    response = generate(client)
    assert response.status_code == 502 and "could not be saved" in response.json()["detail"]


def test_charts_go_to_a_folder_that_can_be_written(tmp_path, monkeypatch):
    fallback = tmp_path / "temp"
    fallback.mkdir()
    monkeypatch.setattr(main.tempfile, "gettempdir", lambda: str(fallback))
    blocked = tmp_path / "occupied.txt"  # a file where a folder should be: nothing can be written there
    blocked.write_text("occupied", encoding="utf-8")
    assert main.writable_dir(blocked / "charts") == fallback / "flowcharts"  # the temp folder instead

    preferred = tmp_path / "preferred"
    assert main.writable_dir(preferred) == preferred and preferred.is_dir()  # used when it works

    def read_only(self, *args, **kwargs):
        raise OSError("read-only file system")

    monkeypatch.setattr(main.Path, "mkdir", read_only)
    assert main.writable_dir(preferred) == preferred  # nothing works: reported later, as a clear error
    assert not list(tmp_path.rglob("*.tmp"))  # the write tests leave nothing behind


def test_tidying_never_breaks_a_request(client, generation, monkeypatch):
    main.OUTPUT_DIR.mkdir()
    stale = main.OUTPUT_DIR / "fc_c00000000001.html"
    stale.write_text("old", encoding="utf-8")
    yesterday = time.time() - 25 * 3600
    os.utime(stale, (yesterday, yesterday))

    def busy(self, **kwargs):
        raise PermissionError("file is busy")

    monkeypatch.setattr(main.Path, "unlink", busy)  # the disk refuses to let go of anything
    response = generate(client)
    assert response.status_code == 200 and stale.is_file()


# ------------------------------------------------------------------ the crew (real crewAI objects, no calls made)
def test_every_request_gets_its_own_crew(monkeypatch):
    monkeypatch.setattr(main, "get_llm", lambda: main.LLM(model=f"gemini/{main.GEMINI_MODEL}", api_key="dummy-key"))
    first_crew, first_final = main.build_crew("a")
    second_crew, second_final = main.build_crew("b")
    assert first_crew is not second_crew and first_final is not second_final
    assert [t.name for t in first_crew.tasks] == ["requirements", "code", "validation"]
    assert first_crew.tasks[1].context == [first_crew.tasks[0]] and first_final.context == [first_crew.tasks[1]]
    for text in (main.REQUIREMENTS_TASK, main.CODE_TASK, main.VALIDATION_TASK):
        assert set(re.findall(r"\{(\w+)\}", text)) <= {"query"}  # the only placeholder crewAI has to fill
    assert "{query}" in main.REQUIREMENTS_TASK
    for agent in first_crew.agents:
        assert not agent.memory and agent.allow_delegation is False and agent.max_iter == 4


def test_telemetry_stays_off():
    assert os.environ["CREWAI_DISABLE_TELEMETRY"] == "true"
