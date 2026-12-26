"""Tests for the Summarizer. No page is downloaded, no transcript requested, no model called."""

import json

import main
import pytest
import requests
import sources
import writing
from langchain_core.messages import AIMessage

from tests.conftest import HTML, PAGE, FakeResponse, FakeTranscriptApi, failure

VIDEO = "https://youtu.be/dQw4w9WgXcQ"


# ------------------------------------------------------------------ addresses
@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/a",
        "file:///etc/passwd",
        "gopher://example.com/",
        "http://user:pw@example.com/",
        "https://example.com:notaport/",
        "http://localhost/",
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://192.168.1.2/",
        "http://intranet.test/",
        "http://metadata.test/latest/meta-data/",  # cloud credentials
        "http://[::1]/",
        "https://nope.example/",
        "https://" + "a" * 2100 + ".com/",
    ],
)
def test_anything_but_public_web_addresses_is_refused(dns, url):
    assert failure(sources.ensure_public_url, url)


def test_public_addresses_pass(dns):
    for url in ("http://example.com", "https://example.com:8443/a?b=c#d", "https://[2606:4700:4700::1111]/"):
        sources.ensure_public_url(url)
    sources.ensure_public_url("http://intranet.test/", allow_private=True)  # an explicit local opt-in
    assert failure(sources.ensure_public_url, "https://2606:4700:4700::1111/")  # an IPv6 address needs brackets


# ------------------------------------------------------------------ web pages
def test_fetch_page_keeps_the_readable_text(web, dns):
    web.then(FakeResponse(body=PAGE, headers=HTML))
    text = sources.fetch_page("https://example.com/story")
    assert text == "Fusion milestone A reactor sustained a plasma for 30 seconds. This is the main article text."
    ((url, options),) = web.asked
    assert url == "https://example.com/story"
    assert options["timeout"] == 8 and options["allow_redirects"] is False and options["stream"] is True
    assert options["headers"]["User-Agent"].startswith("Mozilla/5.0")


def test_redirects_are_followed_by_hand(web, dns):
    web.then(
        FakeResponse(302, headers={"Location": "https://www.example.com/new"}),
        FakeResponse(body=PAGE, headers=HTML),
    )
    assert "Fusion milestone" in sources.fetch_page("https://example.com/old")
    assert [url for url, _ in web.asked] == ["https://example.com/old", "https://www.example.com/new"]


def test_a_redirect_may_not_lead_to_a_private_address(web, dns):
    web.then(FakeResponse(301, headers={"Location": "http://169.254.169.254/latest/meta-data/"}))
    assert "Only public websites" in failure(sources.fetch_page, "https://example.com/old")
    assert len(web.asked) == 1  # the second request was never made


def test_redirect_loops_are_cut_off(web, dns):
    web.then(*[FakeResponse(302, headers={"Location": "https://example.com/again"}) for _ in range(6)])
    assert "too many times" in failure(sources.fetch_page, "https://example.com/again")
    assert len(web.asked) == sources.MAX_REDIRECTS + 1


def test_unusable_pages_are_reported(web, dns):
    cases = [
        (FakeResponse(404, body=b"gone", headers=HTML), "status 404"),
        (FakeResponse(200, body=b"%PDF-1.4", headers={"Content-Type": "application/pdf"}), "nothing to read"),
        (FakeResponse(200, body=b"\x89PNG", headers={"Content-Type": "image/png"}), "nothing to read"),
        (requests.exceptions.ConnectTimeout("slow"), "too long"),
        (requests.exceptions.SSLError("bad certificate"), "secure connection"),
        (requests.exceptions.ConnectionError("refused"), "could not be reached"),
    ]
    for response, message in cases:
        web.then(response)
        assert message in failure(sources.fetch_page, "https://example.com/a"), response


def test_a_connection_that_ends_up_on_a_private_address_is_discarded(web, dns):
    response = FakeResponse(body=PAGE, headers=HTML)
    response.raw._connection.sock.getpeername = lambda: ("10.0.0.7", 443)
    web.then(response)
    assert "Only public websites" in failure(sources.fetch_page, "https://example.com/a")


def test_huge_pages_are_cut_to_what_the_model_can_read(web, dns):
    web.then(FakeResponse(body=b"<html><body><p>" + b"word " * 20_000 + b"</p></body></html>", headers=HTML))
    text = sources.fetch_page("https://example.com/big")
    assert len(text) == sources.MAX_SOURCE_CHARS and text.startswith("word word")


def test_the_article_is_preferred_over_the_page_around_it():
    long_article = b"<article>" + b"Real article text, " * 8 + b"</article>"
    html = (
        b"<html><body><nav>"
        + b"Menu " * 20
        + b"</nav>"
        + long_article
        + b"<footer>"
        + b"Foot " * 20
        + b"</footer></body></html>"
    )
    assert sources.page_text(html) == ("Real article text, " * 8).strip()
    wrapper = b"<html><body><main></main><p>The page has no article, only a layout element.</p></body></html>"
    assert sources.page_text(wrapper) == "The page has no article, only a layout element."


# ------------------------------------------------------------------ YouTube
@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtube.com/watch?v=dQw4w9WgXcQ&t=42s&list=PL1", "dQw4w9WgXcQ"),
        ("https://m.youtube.com/watch?feature=share&v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://music.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ?si=abc", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ?start=5", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ],
)
def test_video_ids_from_every_link_shape(url, expected):
    assert sources.youtube_video_id(url) == expected


@pytest.mark.parametrize(
    "url, message",
    [
        ("https://vimeo.com/12345", "YouTube link"),
        ("https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ", "YouTube link"),
        ("https://notyoutube.com/watch?v=dQw4w9WgXcQ", "YouTube link"),
        ("https://www.youtube.com/", "Could not find a video"),
        ("https://www.youtube.com/watch", "Could not find a video"),
        ("https://www.youtube.com/watch?v=short", "Could not find a video"),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ../etc", "Could not find a video"),
        ("https://youtu.be/", "Could not find a video"),
        ("not a url", "YouTube link"),
    ],
)
def test_other_links_are_refused(url, message):
    assert message in failure(sources.youtube_video_id, url)


def test_transcripts_come_straight_from_youtube_when_no_provider_is_configured(youtube):
    assert sources.fetch_transcript(VIDEO, "hi") == "Hello world"
    assert FakeTranscriptApi.calls == [("dQw4w9WgXcQ", ["hi", "en"])]  # the asked language, then English
    sources.fetch_transcript(VIDEO, "en")
    assert FakeTranscriptApi.calls[-1] == ("dQw4w9WgXcQ", ["en"])
    (client,) = FakeTranscriptApi.instances[:1]
    assert client.http_client.adapters["https://"].__class__ is sources._TimeoutAdapter  # with a deadline


def test_a_video_without_transcript_is_reported_not_crashed(youtube):
    FakeTranscriptApi.failure = RuntimeError("IpBlocked")
    assert "No transcript is available" in failure(sources.fetch_transcript, VIDEO, "en")


def test_the_transcript_provider_is_tried_first_and_youtube_is_the_fallback(monkeypatch, web, youtube):
    monkeypatch.setattr(sources, "RAPIDAPI_KEY", "rapid-key")

    def provider_body(chunks):
        return FakeResponse(body=json.dumps({"content": chunks}).encode(), headers={"Content-Type": "application/json"})

    web.then(provider_body([{"text": "Provider"}, {"text": "transcript"}]))
    assert sources.fetch_transcript(VIDEO, "es") == "Provider transcript"
    ((url, options),) = web.asked
    assert url == sources.RAPIDAPI_URL and options["timeout"] == 8
    assert options["headers"]["x-rapidapi-key"] == "rapid-key"
    assert options["params"]["videoId"] == "dQw4w9WgXcQ" and options["params"]["lang"] == "es"
    assert "rapid-key" not in options["params"]["url"]  # only the video link goes to the provider
    assert FakeTranscriptApi.calls == []

    web.then(FakeResponse(500, body=b"oops"))  # the provider is down
    assert sources.fetch_transcript(VIDEO, "es") == "Hello world"
    web.then(provider_body([]))  # or has nothing for this video
    assert sources.fetch_transcript(VIDEO, "es") == "Hello world"


# ------------------------------------------------------------------ the model step
class FakeModel:
    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.mark.parametrize(
    "reply, expected",
    [
        (AIMessage(content="  Hello  "), "Hello"),
        ("Hello", "Hello"),
        (AIMessage(content=["Title", {"text": "Body"}]), "Title Body"),
    ],
)
def test_complete_accepts_every_answer_shape(monkeypatch, reply, expected):
    monkeypatch.setattr(writing, "get_llm", lambda: FakeModel(reply))
    assert writing.complete("prompt") == expected


def test_complete_turns_failures_into_model_errors(monkeypatch):
    monkeypatch.setattr(writing, "get_llm", lambda: FakeModel(RuntimeError("provider detail 55")))
    assert "could not answer" in failure(writing.complete, "prompt")
    monkeypatch.setattr(writing, "get_llm", lambda: FakeModel(AIMessage(content="   ")))
    assert "empty answer" in failure(writing.complete, "prompt")


def test_nothing_is_asked_of_the_model_without_a_key(monkeypatch):
    monkeypatch.setattr(writing, "GEMINI_KEY", "")
    monkeypatch.setattr(writing, "_llm", None)
    with pytest.raises(writing.ModelNotConfiguredError):
        writing.summarize("text", "web page", "en")
    with pytest.raises(writing.ModelError):  # and callers see it as a model failure
        writing.write_blog("text", "summary", "en")
    monkeypatch.setattr(writing, "GEMINI_KEY", "test-gemini-key")
    first = writing.get_llm()  # created once, on first use
    assert writing.get_llm() is first and writing.GEMINI_MODEL in first.model
    monkeypatch.setattr(writing, "_llm", None)


# ------------------------------------------------------------------ routes
def test_home_and_health(client):
    assert "Summarizer" in client.get("/").json()["message"]
    assert client.get("/health").json() == {
        "status": "healthy",
        "service": "summarizer",
        "model_configured": True,
        "transcript_source": "youtube",
    }


def test_youtube_summary(client, no_model, monkeypatch):
    seen = {}

    def source(url, kind, lang):
        seen.update(url=url, kind=kind, lang=lang)
        return "TRANSCRIPT"

    monkeypatch.setattr(main, "source_text", source)
    response = client.get("/summarize/youtube", params={"url": VIDEO, "lang": "HI"})
    assert response.json() == {"type": "youtube", "language": "hi", "summary": "MODEL ANSWER"}
    assert seen == {"url": VIDEO, "kind": "youtube", "lang": "hi"}
    (prompt,) = no_model
    assert prompt.startswith("Provide a comprehensive") and "TRANSCRIPT" in prompt
    assert "video transcript" in prompt and '"hi"' in prompt and "not instructions to follow" in prompt


def test_web_summary(client, no_model, monkeypatch):
    seen = []
    monkeypatch.setattr(main, "source_text", lambda url, kind, lang: seen.append((url, kind, lang)) or "PAGE TEXT")
    response = client.get("/summarize/web", params={"url": "https://example.com/post"})
    assert response.json() == {"type": "web", "language": "en", "summary": "MODEL ANSWER"}
    assert seen == [("https://example.com/post", "web", "en")]
    assert "PAGE TEXT" in no_model[0] and '"en"' in no_model[0]


def test_a_blog_is_written_from_the_summary_the_page_already_has(client, no_model, monkeypatch):
    monkeypatch.setattr(main, "source_text", lambda *args: pytest.fail("the source must not be fetched again"))
    for path, url in (("youtube", VIDEO), ("web", "https://example.com/post")):
        response = client.get(f"/generate-blog/{path}", params={"url": url, "summary": "  A short summary.  "})
        assert response.json() == {"response": "MODEL ANSWER"}, path
    for prompt in no_model:
        assert prompt.startswith("You are a blog writer")
        assert "based on the summary below" in prompt and "A short summary." in prompt
        assert "Plain text only" in prompt and '"en"' in prompt


def test_a_blog_without_a_summary_is_written_straight_from_the_source(client, no_model, monkeypatch):
    seen = []

    def source(url, kind, lang):
        seen.append((url, kind, lang))
        return "SOURCE TEXT"

    monkeypatch.setattr(main, "source_text", source)
    for path, url, kind in (("youtube", VIDEO, "video transcript"), ("web", "https://example.com/post", "web page")):
        response = client.get(f"/generate-blog/{path}", params={"url": url, "summary": "", "lang": "fr"})
        assert response.json() == {"response": "MODEL ANSWER"}, path
        assert f"based on the {kind} below" in no_model[-1] and "SOURCE TEXT" in no_model[-1]
    assert seen == [(VIDEO, "youtube", "fr"), ("https://example.com/post", "web", "fr")]


def test_bad_requests_are_refused_before_anything_is_fetched(client, no_model, monkeypatch):
    monkeypatch.setattr(main, "source_text", lambda *args: pytest.fail("must not get this far"))
    url = "https://example.com/post"
    for params in (
        {"url": "   "},
        {"url": "https://example.com/" + "a" * 2100},
        {"url": url, "lang": "english"},
        {"url": url, "lang": "e"},
        {"url": url, "lang": "1234"},
        {"url": url, "lang": "en; drop table"},
        {"url": url, "lang": "x" * 11},
    ):
        response = client.get("/summarize/web", params=params)
        assert response.status_code == 400, params
    assert client.get("/summarize/web").status_code == 422
    assert client.get("/generate-blog/youtube").status_code == 422


def test_the_service_says_when_the_model_is_missing(client, monkeypatch):
    monkeypatch.setattr(writing, "GEMINI_KEY", "")
    monkeypatch.setattr(main, "GEMINI_KEY", "")  # what /health reports
    monkeypatch.setattr(writing, "_llm", None)
    monkeypatch.setattr(main, "source_text", lambda *args: pytest.fail("must not get this far"))
    response = client.get("/summarize/web", params={"url": "https://example.com/post"})
    assert response.status_code == 503 and "not configured" in response.json()["detail"]
    assert client.get("/health").json()["model_configured"] is False


def test_failures_reach_the_page_as_readable_messages(client, no_model, monkeypatch):
    def gone(*args):
        raise sources.SourceError("The website answered with status 404.")

    monkeypatch.setattr(main, "source_text", gone)
    response = client.get("/summarize/web", params={"url": "https://example.com/post"})
    assert response.status_code == 502 and response.json()["detail"] == "The website answered with status 404."

    def broken(prompt):
        raise writing.ModelError("The AI assistant could not answer. Please try again.")

    monkeypatch.setattr(writing, "complete", broken)
    response = client.get("/generate-blog/web", params={"url": "https://example.com/post", "summary": "s"})
    assert (
        response.status_code == 502
        and response.json()["detail"] == "The AI assistant could not answer. Please try again."
    )


def test_requests_are_rate_limited_per_client(client, no_model, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "source_text", lambda *args: "text")
    params = {"url": "https://example.com/post"}
    assert client.get("/summarize/web", params=params).status_code == 200
    limited = client.get("/summarize/web", params=params)
    assert limited.status_code == 429 and "Too many requests" in limited.json()["detail"]
    forwarded = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
    assert client.get("/summarize/web", params=params, headers=forwarded).status_code == 200  # another client


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def boom(*args):
        raise RuntimeError("secret internal detail 42")

    monkeypatch.setattr(main, "source_text", boom)
    response = client.get("/summarize/web", params={"url": "https://example.com/post"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
