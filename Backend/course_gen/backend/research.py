"""What the agents look up while working: web search results and a Wikipedia summary.

The tools only gather material. Writing is left to the agents, so each step is
one model call instead of two, and a search outage degrades to the model's own
knowledge instead of failing the whole course.
"""

import logging
from datetime import datetime

from config import TAVILY_KEY
from crewai.tools import BaseTool
from langchain_community.tools import WikipediaQueryRun
from langchain_community.utilities import WikipediaAPIWrapper
from langchain_tavily import TavilySearch
from pydantic import BaseModel, Field

log = logging.getLogger("course_gen.research")

MAX_RESULTS = 5
MAX_CHARS_PER_QUERY = 1500  # keeps the prompts small
MAX_WIKI_CHARS = 800
UNAVAILABLE = "Search is unavailable right now. Work from your own knowledge, and say so where it matters."


class ResearchInput(BaseModel):
    course: str = Field(..., description="The course subject to look up")


def web_search(queries: list[str], course: str, max_results: int = MAX_RESULTS) -> str:
    """The results of several searches, each cut to `MAX_CHARS_PER_QUERY`. Empty when search is off or down."""
    if not TAVILY_KEY:
        return ""
    search = TavilySearch(tavily_api_key=TAVILY_KEY, topic="general", max_results=max_results)
    year = datetime.now().year
    sections = []
    for query in queries:
        query = query.format(course=course, year=year)
        try:
            result = str(search.invoke({"query": query}))
            if result.strip():
                sections.append(f"=== {query} ===\n{result[:MAX_CHARS_PER_QUERY]}")
        except Exception as exc:
            log.warning("A search failed (%s)", type(exc).__name__)
    return "\n\n".join(sections)


def wikipedia_summary(course: str) -> str:
    """A short encyclopedia overview, or an empty string when there is none."""
    try:
        lookup = WikipediaQueryRun(api_wrapper=WikipediaAPIWrapper(top_k_results=2, doc_content_chars_max=4000))
        summary = str(lookup.invoke(course))[:MAX_WIKI_CHARS]
    except Exception as exc:
        log.warning("Wikipedia lookup failed (%s)", type(exc).__name__)
        return ""
    if not summary.strip() or summary.startswith("No good Wikipedia Search Result"):
        return ""
    return f"\n\n=== Wikipedia ===\n{summary}"


class ResearchTool(BaseTool):
    """Searches the web (and optionally Wikipedia) for one course subject.

    One instance per request; `queries` holds "{course}" and "{year}" placeholders.
    """

    name: str = "research"
    description: str = "Looks up material about a course subject."
    args_schema: type[BaseModel] = ResearchInput
    queries: list[str] = []
    with_wikipedia: bool = False

    def _run(self, course: str) -> str:
        course = (course or "").strip()
        if not course:
            return "No subject was given."
        material = web_search(self.queries, course)
        if self.with_wikipedia:
            material += wikipedia_summary(course)
        return material.strip() or UNAVAILABLE
