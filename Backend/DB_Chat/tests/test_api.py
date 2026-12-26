"""Tests for Database Speaks. No database, DNS lookup or model call is ever made."""

import main
import pytest
from fastapi import HTTPException
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy import create_engine, text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool, StaticPool

from tests.conftest import FakeDatabase, payload


def rejected(function, *args, **kwargs) -> HTTPException:
    with pytest.raises(HTTPException) as info:
        function(*args, **kwargs)
    return info.value


# ------------------------------------------------------------------ which databases may be contacted
def test_public_hosts_pass(dns):
    for host in ("db.example.com", " 93.184.216.34 ", "[2606:4700:4700::1111]", "2606:4700:4700::1111", "v6.test"):
        main.ensure_public_host(host)


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.2",
        "169.254.169.254",  # cloud metadata
        "::1",
        "0.0.0.0",
        "internal.test",
        "metadata.test",
        "[::ffff:10.0.0.5]",
    ],
)
def test_private_and_internal_hosts_are_refused(dns, host):
    error = rejected(main.ensure_public_host, host)
    assert error.status_code == 400
    assert error.detail == ("mysql_host must be a public address; private and internal hosts are not allowed.")


@pytest.mark.parametrize(
    "host",
    [
        "",
        "   ",
        "http://db.example.com",
        "user@db.example.com",
        "db.example.com:3306",
        "db.example.com/path",
        "db.example.com?x=1",
        "db .example.com",
        "db\\example.com",
        "x" * 254,
    ],
)
def test_malformed_hosts_are_refused_without_a_lookup(monkeypatch, host):
    def never(*_args, **_kwargs):
        raise AssertionError("a malformed host must not be looked up")

    monkeypatch.setattr(main.socket, "getaddrinfo", never)
    error = rejected(main.ensure_public_host, host)
    assert error.status_code == 400 and error.detail == "mysql_host must be a hostname or IP address."


def test_unknown_host_is_reported(dns):
    error = rejected(main.ensure_public_host, "nope.test")
    assert error.status_code == 400 and "Could not resolve" in error.detail


def test_private_hosts_need_an_explicit_opt_in(dns):
    main.ensure_public_host("internal.test", allow_private=True)
    main.ensure_public_host("127.0.0.1", allow_private=True)
    assert rejected(main.ensure_public_host, "db.example.com:3306", allow_private=True).status_code == 400


# ------------------------------------------------------------------ connection details
@pytest.mark.parametrize(
    "text, expected", [(None, 3306), ("", 3306), ("3307", 3307), (" 3307 ", 3307), ("1", 1), ("65535", 65535)]
)
def test_port_defaults_and_valid_values(text, expected):
    assert main.parse_port(text) == expected


@pytest.mark.parametrize("text", ["0", "65536", "-1", "+3306", "abc", "33.6", "3 306", "\u0663\u0663\u0660\u0666"])
def test_invalid_ports_are_refused(text):
    error = rejected(main.parse_port, text)
    assert error.status_code == 400 and "1 and 65535" in error.detail


def test_connection_details_reach_the_driver_untouched():
    password = "p@ss:w/d%#x?y&z=1"
    request = main.ChatRequest(
        query="q",
        mysql_host="db.example.com",
        mysql_user="reader",
        mysql_password=password,
        mysql_db="shop",
    )
    url = main.build_url(request, main.parse_port(request.mysql_port))
    assert url.drivername == "mysql+mysqlconnector"
    assert (url.host, url.port, url.database, url.username) == ("db.example.com", 3306, "shop", "reader")
    _args, driver_params = mysql.mysqlconnector.dialect().create_connect_args(url)
    assert driver_params["user"] == "reader" and driver_params["password"] == password
    assert password not in str(url)  # the URL may end up in a log line
    rendered = url.render_as_string(hide_password=False)
    assert make_url(rendered).password == password  # and it survives even a round trip as text


# ------------------------------------------------------------------ read-only sessions
class FakeCursor:
    def __init__(self, statements):
        self.statements = statements
        self.closed = False

    def execute(self, statement):
        self.statements.append(statement)

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self):
        self.statements = []
        self.cursor_object = FakeCursor(self.statements)

    def cursor(self):
        return self.cursor_object


def test_every_connection_is_made_read_only():
    connection = FakeConnection()
    main.make_session_read_only(connection, None)
    assert connection.statements == ["SET SESSION TRANSACTION READ ONLY"]
    assert connection.cursor_object.closed


def test_open_database_registers_the_listener_and_disposes_a_failed_engine(monkeypatch, dns):
    class FakeEngine:
        def __init__(self, url, **kwargs):
            self.url = url
            self.kwargs = kwargs
            self.disposed = 0

        def dispose(self):
            self.disposed += 1

    engines, listeners = [], []

    def create_engine(url, **kwargs):
        engines.append(FakeEngine(url, **kwargs))
        return engines[-1]

    monkeypatch.setattr(main, "create_engine", create_engine)
    monkeypatch.setattr(main.event, "listen", lambda target, name, function: listeners.append((target, name, function)))

    def cannot_connect(engine):
        raise RuntimeError("Access denied for user 'reader'@'host' (using password: YES)")

    monkeypatch.setattr(main, "SQLDatabase", cannot_connect)
    error = rejected(main.open_database, main.ChatRequest(**payload(mysql_port="6506")))
    assert error.status_code == 502 and "Access denied" not in error.detail

    (engine,) = engines
    assert engine.disposed == 1
    assert engine.kwargs["poolclass"] is NullPool
    assert engine.kwargs["connect_args"] == {"connection_timeout": 10}
    assert (listeners[0][0], listeners[0][1], listeners[0][2]) == (engine, "connect", main.make_session_read_only)
    assert (engine.url.host, engine.url.port, engine.url.database) == ("db.example.com", 6506, "shop")

    sentinel = object()
    monkeypatch.setattr(main, "SQLDatabase", lambda engine: sentinel)
    assert main.open_database(main.ChatRequest(**payload())) is sentinel


# ------------------------------------------------------------------ rate limiting
def test_rate_limit_window_slides_per_key(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(main.time, "monotonic", lambda: clock["now"])
    assert main.allow_request("a", limit=2) and main.allow_request("a", limit=2)
    assert not main.allow_request("a", limit=2)
    assert main.allow_request("b", limit=2)  # every key has its own allowance
    clock["now"] += 61
    assert main.allow_request("a", limit=2)  # old hits have left the window
    assert all(main.allow_request("c", limit=0) for _ in range(20))  # 0 switches the limit off


def test_chat_is_rate_limited_per_client(client, dns, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    monkeypatch.setattr(main, "create_engine", lambda *a, **kw: pytest.fail("must not get this far"))

    body = payload(mysql_host="10.0.0.5")  # refused before any connection is attempted
    assert client.post("/chat", json=body).status_code == 400
    assert client.post("/chat", json=body).status_code == 400
    limited = client.post("/chat", json=body)
    assert limited.status_code == 429 and "Too many requests" in limited.text

    # the address comes from X-Forwarded-For (first entry) when a proxy is in front
    forwarded = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
    assert client.post("/chat", json=body, headers=forwarded).status_code == 400
    assert client.post("/chat", json=body, headers=forwarded).status_code == 400
    assert client.post("/chat", json=body, headers=forwarded).status_code == 429


# ------------------------------------------------------------------ routes
def test_root_and_health(client):
    assert "Database Speaks" in client.get("/").json()["message"]
    assert client.get("/health").json() == {"status": "healthy", "service": "db-chat", "model_configured": True}


@pytest.fixture()
def fake_agent(monkeypatch):
    """Replace the model and the agent; records what they were given."""
    calls = {}
    toolkit = object()

    class FakeAgent:
        def invoke(self, payload):
            calls["input"] = payload
            return {"output": "There are 42 users."}

    def toolkit_factory(db, llm):
        calls["toolkit"] = {"db": db, "llm": llm}
        calls["toolkit_object"] = toolkit  # the agent must be built with exactly this
        return toolkit

    def agent_factory(**kwargs):
        calls["agent"] = kwargs
        return FakeAgent()

    monkeypatch.setattr(main, "get_llm", lambda: "the-llm")
    monkeypatch.setattr(main, "SQLDatabaseToolkit", toolkit_factory)
    monkeypatch.setattr(main, "create_sql_agent", agent_factory)
    return calls


def test_chat_answers_from_the_users_database(client, dns, monkeypatch, fake_agent):
    database = FakeDatabase()
    monkeypatch.setattr(main, "open_database", lambda req: database)
    response = client.post("/chat", json=payload(query="  how many users?  "))
    assert response.json() == {"status": "success", "query": "how many users?", "response": "There are 42 users."}
    assert fake_agent["input"] == {"input": "how many users?"}
    assert fake_agent["toolkit"] == {"db": database, "llm": "the-llm"}
    assert fake_agent["agent"]["toolkit"] is fake_agent["toolkit_object"]
    assert fake_agent["agent"]["llm"] == "the-llm"
    assert fake_agent["agent"]["max_execution_time"] == 45 and fake_agent["agent"]["max_iterations"] == 12
    assert database.disposed == 1  # the user's database is let go of


def test_chat_closes_the_database_and_reports_a_failing_agent(client, dns, monkeypatch):
    database = FakeDatabase()

    class Broken:
        def invoke(self, payload):
            raise ValueError("boom: secret internal detail")

    monkeypatch.setattr(main, "open_database", lambda req: database)
    monkeypatch.setattr(main, "get_llm", lambda: "the-llm")
    monkeypatch.setattr(main, "SQLDatabaseToolkit", lambda db, llm: object())
    monkeypatch.setattr(main, "create_sql_agent", lambda **kwargs: Broken())
    response = client.post("/chat", json=payload())
    assert response.status_code == 502 and "secret internal detail" not in response.text
    assert database.disposed == 1


def test_chat_says_when_the_model_is_missing(client, dns, monkeypatch):
    opened = []
    monkeypatch.setattr(main, "GEMINI_KEY", "")
    monkeypatch.setattr(main, "open_database", lambda req: opened.append(req))
    response = client.post("/chat", json=payload())
    assert response.status_code == 503 and opened == []  # the user's database is never opened
    assert client.get("/health").json()["model_configured"] is False


def test_a_stopped_agent_is_an_error_not_an_answer(client, dns, monkeypatch):
    database = FakeDatabase()

    class Stopped:
        def invoke(self, payload):
            return {"output": "Agent stopped due to iteration limit or time limit."}

    monkeypatch.setattr(main, "open_database", lambda req: database)
    monkeypatch.setattr(main, "get_llm", lambda: "the-llm")
    monkeypatch.setattr(main, "SQLDatabaseToolkit", lambda db, llm: object())
    monkeypatch.setattr(main, "create_sql_agent", lambda **kwargs: Stopped())
    response = client.post("/chat", json=payload())
    assert response.status_code == 502 and "more specific question" in response.json()["detail"]
    assert database.disposed == 1


def test_chat_validates_its_input(client, dns, monkeypatch):
    monkeypatch.setattr(main, "create_engine", lambda *a, **kw: pytest.fail("invalid input must not connect"))
    for field in ("query", "mysql_host", "mysql_user", "mysql_password", "mysql_db"):
        response = client.post("/chat", json=payload(**{field: "   "}))
        assert response.status_code == 400, field
    assert client.post("/chat", json=payload(query="x" * 1001)).status_code == 400
    assert client.post("/chat", json=payload(mysql_port="not-a-number")).status_code == 400
    assert client.post("/chat", json=payload(mysql_host="169.254.169.254")).status_code == 400
    assert client.post("/chat", json=payload(mysql_host="nope.test")).status_code == 400
    assert client.post("/chat", json={}).status_code == 422


def test_unexpected_errors_do_not_leak_details(client, dns, monkeypatch):
    def boom(req):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "open_database", boom)
    response = client.post("/chat", json=payload())
    assert response.status_code == 500
    assert response.json() == {"error": "Internal server error", "detail": "Internal server error"}


# ------------------------------------------------------------------ model access
def test_llm_is_created_once_and_needs_a_key(monkeypatch):
    monkeypatch.setattr(main, "_llm", None)
    monkeypatch.setattr(main, "GEMINI_KEY", "")
    with pytest.raises(main.ModelNotConfiguredError):
        main.get_llm()
    monkeypatch.setattr(main, "GEMINI_KEY", "test-gemini-key")
    first = main.get_llm()
    assert main.get_llm() is first and main.GEMINI_MODEL in first.model
    monkeypatch.setattr(main, "_llm", None)


# ------------------------------------------------------------------ the real SQL agent, with a scripted model
class ScriptedChatModel(BaseChatModel):
    """Answers with fixed lines, one per call; stands in for Gemini so nothing leaves the machine."""

    replies: list[str]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = self.replies.pop(0) if self.replies else "Final Answer: (no more lines)"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def memory_database() -> main.SQLDatabase:
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)"))
        connection.execute(text("INSERT INTO users (name) VALUES ('ada'), ('grace')"))
    return main.SQLDatabase(engine)


def test_the_sql_agent_assembles_with_the_installed_libraries():
    """The toolkit only exists in langchain-community, so make sure it still fits the rest."""
    database = memory_database()
    llm = main.get_llm()  # a real client; nothing is sent anywhere
    toolkit = main.SQLDatabaseToolkit(db=database, llm=llm)
    assert {tool.name for tool in toolkit.get_tools()} == {
        "sql_db_list_tables",
        "sql_db_schema",
        "sql_db_query_checker",
        "sql_db_query",
    }
    agent = main.create_sql_agent(
        llm=llm,
        toolkit=toolkit,
        verbose=False,
        handle_parsing_errors="Please answer from the information you already have.",
        top_k=50,
        max_iterations=12,
        max_execution_time=45,
        early_stopping_method="force",
    )
    assert agent.max_iterations == 12 and agent.max_execution_time == 45
    database._engine.dispose()


def test_answer_question_runs_the_real_agent_loop_on_a_scripted_model(monkeypatch):
    database = memory_database()
    model = ScriptedChatModel(
        replies=[
            "Thought: I should look at the tables.\nAction: sql_db_list_tables\nAction Input: ",
            "Thought: I have what I need.\nFinal Answer: There is one table, users, with 2 rows.",
        ]
    )
    monkeypatch.setattr(main, "get_llm", lambda: model)

    assert main.answer_question(database, "how many users?") == "There is one table, users, with 2 rows."
    assert model.replies == []  # two steps: look, then answer
    database._engine.dispose()


def test_chat_endpoint_works_and_disposes_a_real_sql_database(client, dns, monkeypatch):
    database = memory_database()
    disposed = 0
    real_dispose = database._engine.dispose

    def tracked_dispose():
        nonlocal disposed
        disposed += 1
        real_dispose()

    monkeypatch.setattr(database._engine, "dispose", tracked_dispose)
    monkeypatch.setattr(main, "open_database", lambda req: database)
    monkeypatch.setattr(
        main,
        "get_llm",
        lambda: ScriptedChatModel(
            replies=[
                "Thought: List tables.\nAction: sql_db_list_tables\nAction Input: ",
                "Thought: Done.\nFinal Answer: There is one table, users, with 2 rows.",
            ]
        ),
    )

    response = client.post("/chat", json=payload(query="how many users?"))
    assert response.status_code == 200
    assert response.json()["response"] == "There is one table, users, with 2 rows."
    assert disposed == 1


def test_a_model_that_never_finishes_is_cut_off_and_reported(monkeypatch):
    database = memory_database()
    action = "Thought: still looking\nAction: sql_db_list_tables\nAction Input: "
    model = ScriptedChatModel(replies=[action] * 50)  # far more steps than the agent is allowed
    monkeypatch.setattr(main, "get_llm", lambda: model)

    with pytest.raises(main.AgentLimitError):
        main.answer_question(database, "how many users?")
    assert 0 < len(model.replies) < 50  # it stopped at the iteration limit, not when the lines ran out
    database._engine.dispose()
