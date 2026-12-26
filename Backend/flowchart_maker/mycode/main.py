"""Flowchart Maker: a flowchart (as an HTML page) from a plain-language description.

Three agents work one after the other (analyse the request, write the logic as
Python, tidy that code for drawing), and pyflowchart turns the code into a chart.

Run locally:            uvicorn main:app --port 8006
Interactive API docs:   /docs
"""

import os

# Usage traces go to crewAI's telemetry service unless this is set, so it must
# come before crewai is imported.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

import contextlib
import html
import io
import ipaddress
import logging
import re
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from config import (
    CORS_ORIGINS,
    FLOWCHART_DIR,
    FLOWCHART_TTL_HOURS,
    GEMINI_KEY,
    GEMINI_MODEL,
    GENERATION_TIME_LIMIT_SECONDS,
    LOG_LEVEL,
    MAX_CONCURRENT_GENERATIONS,
    MAX_QUERY_LENGTH,
    MAX_STORED_FLOWCHARTS,
    MODEL_TIMEOUT_SECONDS,
    RATE_LIMIT,
)
from crewai import LLM, Agent, Crew, Task
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from pyflowchart import Flowchart, output_html

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("flowchart_maker")

app = FastAPI(
    title="Flowchart Generator API",
    description="Generate flowcharts from natural language queries using AI",
    version="2.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Log the real error, return a generic message (no internals to the client)."""
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


class FlowchartRequest(BaseModel):
    query: str


class FlowchartResponse(BaseModel):
    success: bool
    message: str
    flowchart_id: str
    html_url: str
    download_url: str
    generated_code: str
    flowchart_definition: str

    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Flowchart generated successfully",
                "flowchart_id": "fc_a1b2c3d4e5f6",
                "html_url": "/flowchart/fc_a1b2c3d4e5f6",
                "download_url": "/download/fc_a1b2c3d4e5f6",
                "generated_code": "def check_logic()...",
                "flowchart_definition": "st1=>start...",
            }
        }


class ModelNotConfiguredError(Exception):
    pass


class GenerationError(Exception):
    """No flowchart could be made. The message is safe to show."""


class GenerationTimeout(Exception):
    pass


# ------------------------------------------------------------------ in-memory rate limit
_hits: dict[str, list[float]] = {}
_hits_lock = threading.Lock()


class GenerationSlots:
    """How many flowcharts may be generated at once: each one runs three model calls."""

    def __init__(self, size: int):
        self.size = size
        self._semaphore = threading.BoundedSemaphore(size)
        self._lock = threading.Lock()
        self.running = 0

    def acquire(self) -> bool:
        if not self._semaphore.acquire(blocking=False):
            return False
        with self._lock:
            self.running += 1
        return True

    def release(self) -> None:
        with self._lock:
            self.running -= 1
        self._semaphore.release()


_slots = GenerationSlots(MAX_CONCURRENT_GENERATIONS)


def allow_request(key: str, limit: int | None = None, window_seconds: float = 60.0) -> bool:
    """Sliding-window counter per key, inside this worker process."""
    if limit is None:
        limit = RATE_LIMIT
    if limit <= 0:
        return True
    now = time.monotonic()
    with _hits_lock:
        recent = [stamp for stamp in _hits.get(key, []) if now - stamp < window_seconds]
        if len(recent) >= limit:
            _hits[key] = recent
            return False
        recent.append(now)
        _hits[key] = recent
        if len(_hits) > 10000:
            _hits.clear()
    return True


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"


# ------------------------------------------------------------------ model access
_llm: LLM | None = None


def get_llm() -> LLM:
    global _llm
    if not GEMINI_KEY:
        raise ModelNotConfiguredError("GEMINI_KEY is not set")
    if _llm is None:
        _llm = LLM(model=f"gemini/{GEMINI_MODEL}", api_key=GEMINI_KEY, timeout=MODEL_TIMEOUT_SECONDS, max_retries=1)
    return _llm


# ------------------------------------------------------------------ stored charts
FLOWCHART_ID = re.compile(r"fc_[0-9a-f]{12}")


def writable_dir(preferred: Path) -> Path:
    """Where charts are stored: `preferred` if a file can be written there, else a folder in the temp dir.

    Hosts often run the app as a user without write access to the app folder (HF Spaces does).
    """
    for candidate in (preferred, Path(tempfile.gettempdir()) / "flowcharts"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / f"fc_{uuid.uuid4().hex[:12]}.tmp"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            continue
        return candidate
    return preferred  # nothing works: requests will fail with a clear error


OUTPUT_DIR = writable_dir(Path(FLOWCHART_DIR))


def html_path(flowchart_id: str) -> Path:
    """The chart's file, or 404. The id is built from hex digits only, so it can never point elsewhere."""
    if not FLOWCHART_ID.fullmatch(flowchart_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flowchart not found")
    return OUTPUT_DIR / f"{flowchart_id}.html"


def clean_old_files() -> None:
    """Remove charts past their time (or past the limit) so the disk never fills. Never fails a request."""
    try:
        cutoff = time.time() - FLOWCHART_TTL_HOURS * 3600
        charts = sorted(OUTPUT_DIR.glob("fc_*.html"), key=lambda path: path.stat().st_mtime, reverse=True)
        for index, path in enumerate(charts):
            if index >= MAX_STORED_FLOWCHARTS or path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Could not tidy old flowcharts (%s)", type(exc).__name__)


def write_page(flowchart_id: str, definition: str) -> Path:
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        path = html_path(flowchart_id)
        # The page shows the definition inside a <textarea>. Escape it for that spot, so the
        # text the model wrote (which starts from what a visitor typed) cannot add script to the page.
        with contextlib.redirect_stdout(io.StringIO()):  # output_html announces every file it writes
            output_html(
                output_name=str(path),
                field_name=f"Flowchart {flowchart_id}",
                flowchart=html.escape(definition, quote=False),
            )
        # output_html writes in text mode (Windows line endings there); store the same bytes everywhere.
        page = path.read_text(encoding="utf-8")
        path.write_text(page, encoding="utf-8", newline="\n")
    except OSError as exc:  # the disk is full or the folder is not writable
        log.exception("Flowchart %s could not be written to %s", flowchart_id, OUTPUT_DIR)
        raise GenerationError("The flowchart could not be saved. Please try again in a moment.") from exc
    return path


# ------------------------------------------------------------------ the crew
ANALYZER = {
    "role": "Requirements Analyzer",
    "goal": "Understand user requirements and create a detailed specification for flowchart logic",
    "backstory": (
        "You are an expert business analyst who can understand user requirements "
        "and translate them into clear, detailed specifications for flowcharts. You excel at "
        "identifying the core logic flow, decision points, inputs, and outputs."
    ),
}

CODER = {
    "role": "Flowchart Code Generator",
    "goal": "Generate Python code that represents logic flow for flowchart visualization",
    "backstory": (
        "You are a Python developer specializing in creating code for flowchart "
        "visualization. You write clear, simple functions that show logic flow with:\n"
        "- Clear function definitions\n"
        "- Input/output operations (using variables, not actual input())\n"
        "- Decision points (if/elif/else)\n"
        "- Loops where needed\n"
        "- Comments explaining the flow\n\n"
        "IMPORTANT: The code you generate is ONLY for flowchart visualization, not execution. "
        "Use placeholder variables instead of input() calls."
    ),
}

OPTIMIZER = {
    "role": "Flowchart Optimization Specialist",
    "goal": "Optimize code structure for clear flowchart visualization",
    "backstory": (
        "You are a flowchart expert who ensures code is perfectly structured "
        "for pyflowchart conversion. You verify:\n"
        "- All decision branches are clear\n"
        "- Logic flow is easy to visualize\n"
        "- Variable names are descriptive\n"
        "- The code structure will create a clean flowchart\n\n"
        "You remove any actual execution calls and replace them with conceptual flow."
    ),
}

REQUIREMENTS_TASK = """Analyze this user request and create a flowchart specification:

USER REQUEST: {query}

Create a specification that includes:
1. What the logic flow should represent
2. Required inputs (as variables)
3. Decision points (if/else conditions)
4. Processing steps
5. Outputs (as variable assignments or conceptual results)
6. Any loops or iterations

Focus on the LOGIC FLOW, not actual execution."""

CODE_TASK = """Generate Python code that represents the logic flow for flowchart visualization.

CRITICAL REQUIREMENTS:
- Write a function that shows the logic flow
- Use VARIABLES for inputs, NOT input() calls
- Use clear if/elif/else for decisions
- Use loops (for/while) where needed
- Add comments to explain each step
- Keep variable names descriptive
- The code should visualize flow, not execute
- The code must be valid Python that parses without errors

EXAMPLE FORMAT:
```python
def check_age_logic(age):
    # Check if user is eligible
    if age >= 18:
        result = "Eligible for voting"
        if age >= 21:
            result = "Can drive and vote"
    else:
        result = "Not eligible"
    return result
```

Output ONLY the Python code in a code block.
Format: ```python
[your code here]
```"""

VALIDATION_TASK = """Review and optimize the code for flowchart visualization.

Ensure:
- All decision branches are clearly defined
- Logic flow is sequential and clear
- No actual execution calls (no input(), no real I/O)
- Variable names explain the flow
- Comments describe each decision point
- Structure is optimal for pyflowchart
- The code is valid Python that parses without errors

Remove any:
- Actual input() calls
- print() statements (replace with variable assignments)
- File operations
- Any code that would require execution

Output the final, optimized conceptual code ONLY in a code block.
Format: ```python
[your code here]
```"""


def build_crew(query: str) -> tuple[Crew, Task]:
    """A fresh crew for one request: agents and tasks are never shared between requests."""
    llm = get_llm()

    def agent(profile: dict) -> Agent:
        return Agent(
            role=profile["role"],
            goal=profile["goal"],
            backstory=profile["backstory"],
            llm=llm,
            verbose=False,
            allow_delegation=False,
            memory=False,
            max_iter=4,
        )

    analyzer, coder, optimizer = agent(ANALYZER), agent(CODER), agent(OPTIMIZER)
    requirements_task = Task(
        name="requirements",
        description=REQUIREMENTS_TASK,
        expected_output="Detailed flowchart specification with decision points and flow",
        agent=analyzer,
    )
    code_task = Task(
        name="code",
        description=CODE_TASK,
        expected_output="Conceptual Python code showing logic flow in a code block",
        agent=coder,
        context=[requirements_task],
    )
    validation_task = Task(
        name="validation",
        description=VALIDATION_TASK,
        expected_output="Optimized conceptual Python code in a code block",
        agent=optimizer,
        context=[code_task],
    )
    crew = Crew(
        agents=[analyzer, coder, optimizer],
        tasks=[requirements_task, code_task, validation_task],
        process="sequential",
        verbose=False,
    )
    return crew, validation_task


def run_crew(crew: Crew, inputs: dict) -> None:
    """Run the crew on its own thread, so a stuck call cannot hold the request forever."""
    outcome: dict = {}

    def work():
        try:
            outcome["result"] = crew.kickoff(inputs=inputs)
        except Exception as exc:
            outcome["error"] = exc

    worker = threading.Thread(target=work, name="flowchart-generation", daemon=True)
    worker.start()
    worker.join(GENERATION_TIME_LIMIT_SECONDS)
    if worker.is_alive():
        raise GenerationTimeout
    if "error" in outcome:
        raise outcome["error"]


def extract_python_code(text: str) -> str:
    """The Python from the agents' answer: the last fenced block, else the code-looking lines, else the text."""
    fenced = re.findall(r"```(?:python|py)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        return fenced[-1].strip()

    code_lines: list[str] = []
    in_code = False
    for line in text.split("\n"):
        if re.match(r"\s*(def |class |if |for |while )", line):
            in_code = True
        if in_code:
            code_lines.append(line)
    return "\n".join(code_lines).strip() if code_lines else text.strip()


def generate_flowchart(query: str) -> dict:
    """Run the agents, draw the chart and store its page. Raises GenerationError / GenerationTimeout."""
    flowchart_id = f"fc_{uuid.uuid4().hex[:12]}"
    crew, final_task = build_crew(query)
    run_crew(crew, {"query": query})

    output = getattr(final_task, "output", None)
    code = extract_python_code(str(getattr(output, "raw", "") or ""))
    if not code:
        raise GenerationError("The flowchart could not be generated. Please try again.")
    try:
        definition = Flowchart.from_code(code).flowchart()
    except Exception as exc:
        log.warning("Flowchart %s: the model's code could not be parsed (%s)", flowchart_id, exc)
        raise GenerationError(
            "The logic could not be turned into a flowchart. Please describe the steps more simply and try again."
        ) from exc

    path = write_page(flowchart_id, definition)
    log.info("Flowchart %s written to %s", flowchart_id, path)
    return {"flowchart_id": flowchart_id, "code": code, "definition": definition}


# ------------------------------------------------------------------ routes
@app.get("/")
def root():
    return {
        "message": "Flowchart Generator API",
        "version": app.version,
        "endpoints": {
            "POST /generate": "Generate flowchart from query",
            "GET /flowchart/{flowchart_id}": "View generated flowchart",
            "GET /download/{flowchart_id}": "Download the flowchart page",
            "GET /health": "Health check",
        },
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "flowchart-maker",
        "model_configured": bool(GEMINI_KEY),
        "generations_running": _slots.running,
        "timestamp": datetime.now().isoformat(),
    }


@app.post("/generate", response_model=FlowchartResponse)
def generate_flowchart_endpoint(payload: FlowchartRequest, request: Request):
    if not allow_request(client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please try again in a minute.")
    query = payload.query.strip()
    if not query:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Query cannot be empty")
    if len(query) > MAX_QUERY_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Query too long (max {MAX_QUERY_LENGTH} characters)")
    if not GEMINI_KEY:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The generator is not configured: GEMINI_KEY is missing."
        )
    if not _slots.acquire():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"{MAX_CONCURRENT_GENERATIONS} flowcharts are already being generated. Please try again in a moment.",
        )
    try:
        result = generate_flowchart(query)
    except GenerationTimeout as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, "The flowchart took too long to generate. Please try again."
        ) from exc
    except GenerationError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    except Exception as exc:
        log.exception("Generating a flowchart failed")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The flowchart could not be generated. Please try again."
        ) from exc
    finally:
        _slots.release()
    clean_old_files()

    flowchart_id = result["flowchart_id"]
    return FlowchartResponse(
        success=True,
        message="Flowchart generated successfully",
        flowchart_id=flowchart_id,
        html_url=f"/flowchart/{flowchart_id}",
        download_url=f"/download/{flowchart_id}",
        generated_code=result["code"],
        flowchart_definition=result["definition"],
    )


@app.get("/flowchart/{flowchart_id}", response_class=HTMLResponse)
def get_flowchart(flowchart_id: str):
    path = html_path(flowchart_id)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flowchart not found")
    return HTMLResponse(content=path.read_text(encoding="utf-8"))


@app.get("/download/{flowchart_id}")
def download_flowchart(flowchart_id: str):
    path = html_path(flowchart_id)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flowchart not found")
    return FileResponse(path, media_type="text/html", filename=f"flowchart_{flowchart_id}.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
