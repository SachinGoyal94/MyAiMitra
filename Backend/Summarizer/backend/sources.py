"""Getting the text to work with: a web page or a YouTube transcript.

The addresses come from visitors, so every address is checked before anything
is sent to it (`ensure_public_url`), including each hop of a redirect.
"""

import ipaddress
import logging
import re
import socket
from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from config import (
    ALLOW_PRIVATE_HOSTS,
    FETCH_TIMEOUT_SECONDS,
    MAX_PAGE_BYTES,
    MAX_REDIRECTS,
    MAX_SOURCE_CHARS,
    MAX_URL_LENGTH,
    RAPIDAPI_KEY,
)
from utils import clean_text
from youtube_transcript_api import YouTubeTranscriptApi

log = logging.getLogger("summarizer.sources")

RAPIDAPI_URL = "https://youtube-transcripts.p.rapidapi.com/youtube/transcript"
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}
READABLE_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/plain",
    "application/xml",
    "text/xml",
    "application/json",
)
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
REDIRECTS = (301, 302, 303, 307, 308)


class SourceError(Exception):
    """The page or transcript could not be obtained. The message is safe to show to the user."""


# ------------------------------------------------------------------ address checks
def ensure_public_url(url: str, allow_private: bool = ALLOW_PRIVATE_HOSTS) -> None:
    """Accept only plain http(s) URLs that point at public addresses.

    Without this check, `?url=http://169.254.169.254/` would make the server read
    cloud credentials, or anything else on its own network, and hand the text
    to the model to summarize.
    """
    if len(url) > MAX_URL_LENGTH:
        raise SourceError("That URL is too long.")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as exc:  # malformed address, bad port ...
        raise SourceError("That is not a valid URL.") from exc
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password:
        raise SourceError("Only plain http:// and https:// web addresses are supported.")
    try:
        addresses = [ipaddress.ip_address(host)]  # an IP address needs no lookup
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise SourceError("That address could not be found. Please check the URL.") from exc
        addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
    if allow_private:
        return
    if any(not address.is_global for address in addresses):  # private, loopback, link-local ...
        raise SourceError("Only public websites can be summarized.")


def _connected_to_public_address(response: requests.Response) -> bool:
    """Where the socket actually connected to.

    The name is checked before connecting; this catches a name that answers
    with a public address first and a private one when the connection is made.
    """
    try:
        peer = response.raw._connection.sock.getpeername()[0]
    except Exception:
        return True
    return ipaddress.ip_address(peer).is_global


# ------------------------------------------------------------------ web pages
def page_text(html: bytes) -> str:
    """The readable text of a page: no scripts or styles, one line, no clutter."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe", "head"]):
        tag.decompose()
    whole = clean_text(soup.get_text(" ", strip=True))
    for name in ("article", "main"):  # prefer the article itself over the page around it
        section = soup.find(name)
        if section is not None:
            text = clean_text(section.get_text(" ", strip=True))
            if len(text) >= 0.3 * len(whole):  # not just an empty layout element
                return text[:MAX_SOURCE_CHARS]
    return whole[:MAX_SOURCE_CHARS]


def fetch_page(url: str) -> str:
    """Download a web page and return its text. Raises SourceError when that fails."""
    ensure_public_url(url)
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        try:
            with requests.get(
                current,
                headers=BROWSER_HEADERS,
                timeout=FETCH_TIMEOUT_SECONDS,
                allow_redirects=False,  # followed by hand, so every hop is checked
                stream=True,
            ) as response:
                if response.status_code in REDIRECTS:
                    target = urljoin(current, response.headers.get("Location", ""))
                    ensure_public_url(target)  # a redirect must not lead somewhere private
                    current = target
                    continue
                if response.status_code != 200:
                    raise SourceError(f"The website answered with status {response.status_code}.")
                content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if content_type and content_type not in READABLE_TYPES:
                    raise SourceError("That address does not hold a web page, so there is nothing to read.")
                if not _connected_to_public_address(response):
                    raise SourceError("Only public websites can be summarized.")
                body = bytearray()
                for chunk in response.iter_content(64 * 1024):
                    body.extend(chunk)
                    if len(body) >= MAX_PAGE_BYTES:
                        break
        except requests.exceptions.Timeout as exc:
            raise SourceError("The website took too long to answer.") from exc
        except requests.exceptions.SSLError as exc:
            raise SourceError("A secure connection to that website could not be established.") from exc
        except requests.exceptions.RequestException as exc:
            log.info("Could not fetch %s (%s)", current, type(exc).__name__)
            raise SourceError("The website could not be reached. Please check the URL.") from exc
        return page_text(bytes(body))
    raise SourceError("That URL redirects too many times.")


# ------------------------------------------------------------------ YouTube transcripts
def youtube_video_id(url: str) -> str:
    """The 11-character video ID from a YouTube link. Raises SourceError for anything else."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError as exc:
        raise SourceError("That is not a valid YouTube link.") from exc
    if host == "youtu.be":
        video_id = parts.path.strip("/").split("/")[0]
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if parts.path == "/watch":
            video_id = parse_qs(parts.query).get("v", [""])[0]
        else:
            sections = parts.path.strip("/").split("/")
            video_id = sections[1] if len(sections) > 1 and sections[0] in ("shorts", "embed", "live", "v") else ""
    else:
        raise SourceError("Please use a YouTube link such as youtube.com/watch?v=... or youtu.be/....")
    if not VIDEO_ID.fullmatch(video_id):
        raise SourceError("Could not find a video in that link.")
    return video_id


def _rapidapi_transcript(video_id: str, language: str) -> str:
    response = requests.get(
        RAPIDAPI_URL,
        headers={
            "x-rapidapi-key": RAPIDAPI_KEY,
            "x-rapidapi-host": "youtube-transcripts.p.rapidapi.com",
        },
        params={
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "videoId": video_id,
            "chunkSize": "500",
            "text": "false",
            "lang": language,
        },
        timeout=FETCH_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and isinstance(data.get("content"), list):
        chunks = data["content"]
    elif isinstance(data, list):
        chunks = data
    else:
        raise ValueError("Unexpected transcript format")
    return clean_text(" ".join(chunk["text"] for chunk in chunks if isinstance(chunk, dict) and chunk.get("text")))


class _TimeoutAdapter(requests.adapters.HTTPAdapter):
    """Gives every request a deadline; the transcript library sets none."""

    def send(self, request, timeout=None, **kwargs):
        return super().send(request, timeout=timeout or FETCH_TIMEOUT_SECONDS, **kwargs)


def _youtube_transcript(video_id: str, language: str) -> str:
    session = requests.Session()
    session.mount("https://", _TimeoutAdapter())
    session.mount("http://", _TimeoutAdapter())
    api = YouTubeTranscriptApi(http_client=session)  # a new one each time: it is not thread-safe
    languages = ["en"] if language == "en" else [language, "en"]
    try:
        fetched = api.fetch(video_id, languages=languages)
    except Exception as exc:
        log.info("YouTube gave no transcript for %s (%s)", video_id, type(exc).__name__)
        raise SourceError(
            "No transcript is available for this video. Check that it has captions, or try another video."
        ) from exc
    return clean_text(" ".join(snippet.text for snippet in fetched))


def fetch_transcript(page_url: str, language: str) -> str:
    """The video's transcript in `language` where available, otherwise in English."""
    video_id = youtube_video_id(page_url)
    if RAPIDAPI_KEY:
        try:
            text = _rapidapi_transcript(video_id, language)
            if text:
                return text[:MAX_SOURCE_CHARS]
        except Exception as exc:
            log.warning("Transcript provider failed for %s (%s)", video_id, type(exc).__name__)
    return _youtube_transcript(video_id, language)[:MAX_SOURCE_CHARS]
