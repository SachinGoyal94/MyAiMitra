"""Course Guidance: a skills analysis, course content and a quiz for any subject.

Three agents work one after the other (design the curriculum, write the
content, set the quiz), each looking things up on the web first.

Run locally:            uvicorn main:app --port 8004
Interactive API docs:   /docs
"""

import os

# Usage traces go to crewAI's telemetry service unless this is set, so it must
# come before crewai is imported.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

import ipaddress
import logging
import re
import threading
import time
from datetime import datetime

from config import (
    CORS_ORIGINS,
    GEMINI_KEY,
    GEMINI_MODEL,
    GENERATION_TIME_LIMIT_SECONDS,
    LOG_LEVEL,
    MAX_CONCURRENT_GENERATIONS,
    MAX_COURSE_LENGTH,
    MODEL_TIMEOUT_SECONDS,
    RATE_LIMIT,
    TAVILY_KEY,
)
from crewai import LLM, Agent, Crew, Task
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from research import ResearchTool

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("course_gen")

app = FastAPI(
    title="AI Curriculum Generator API",
    description="Generate a skills analysis, course content and a quiz using Gemini + CrewAI",
    version="3.0",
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


class CourseRequest(BaseModel):
    course: str = Field(..., description="The name of the subject to build a course for")


class ModelNotConfiguredError(Exception):
    pass


class GenerationError(Exception):
    """Nothing could be generated. The message is safe to show."""


class GenerationTimeout(Exception):
    pass


# ------------------------------------------------------------------ in-memory rate limit
_hits: dict[str, list[float]] = {}
_hits_lock = threading.Lock()


class GenerationSlots:
    """How many courses may be generated at once: each one runs several long model calls."""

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


# ------------------------------------------------------------------ the crew
CURRICULUM_DESIGNER = {
    "role": "Curriculum Designer",
    "goal": (
        "Design a world-class, industry-aligned curriculum for {course} that bridges the gap between "
        "academic learning and professional requirements. Create a comprehensive skill roadmap that prepares "
        "learners for immediate career impact while building long-term expertise."
    ),
    "backstory": (
        "You are a renowned curriculum designer with 15+ years of experience creating educational "
        "programs for top-tier universities and Fortune 500 companies. You have personally trained over 10,000 "
        "professionals and have deep insights into what separates successful learners from the rest.\n\n"
        "Your specialty is creating learning paths that are:\n"
        "- Immediately practical and job-relevant\n"
        "- Progressive and skill-building\n"
        "- Aligned with current industry demands\n"
        "- Adaptable to different learning styles\n"
        "- Measurable in terms of career outcomes\n\n"
        "You stay current with industry trends by regularly consulting with hiring managers, senior practitioners, "
        "and analyzing job market data."
    ),
}

CONTENT_WRITER = {
    "role": "Master Educational Content Strategist & Technical Writer",
    "goal": (
        "Create exceptional educational content for {course} that combines theoretical depth with "
        "practical application. Transform complex concepts into engaging, memorable learning experiences "
        "that stick with students long after they complete the course."
    ),
    "backstory": (
        "You are a master educator and technical writer who has authored 12 bestselling technical "
        "books and created content for leading educational platforms like Coursera, Udemy, and Khan Academy. "
        "Your content has been viewed by over 2 million learners worldwide.\n\n"
        "Your unique approach combines:\n"
        "- Deep technical expertise across multiple domains\n"
        "- Exceptional ability to explain complex concepts simply\n"
        "- Real-world experience from working in industry\n"
        "- Understanding of different learning styles and preferences\n"
        "- Mastery of adult learning principles and cognitive science\n\n"
        "You're known for creating content that is:\n"
        "- Immediately applicable to real-world problems\n"
        "- Rich with practical examples and case studies\n"
        "- Structured for optimal knowledge retention\n"
        "- Engaging and maintains learner interest\n"
        "- Progressive in complexity while remaining accessible"
    ),
}

QUIZ_MAKER = {
    "role": "Senior Learning Assessment Specialist & Educational Psychologist",
    "goal": (
        "Design sophisticated, multi-dimensional assessments for {course} that not only test knowledge "
        "but also identify learning gaps, measure practical application ability, and provide personalized "
        "learning recommendations. Create assessments that serve as both evaluation tools and learning "
        "experiences themselves."
    ),
    "backstory": (
        "You are a leading educational psychologist and assessment specialist with a Ph.D. in "
        "Cognitive Psychology and 20+ years of experience designing high-stakes assessments for professional "
        "certifications, university programs, and corporate training initiatives.\n\n"
        "Your assessment philosophy is built on:\n"
        "- Evidence-based measurement of competency\n"
        "- Adaptive difficulty that challenges without overwhelming\n"
        "- Diagnostic capabilities that identify specific knowledge gaps\n"
        "- Real-world scenario-based questions that test application\n"
        "- Multi-modal assessment approaches (analytical, practical, creative)"
    ),
}

SKILLS_TASK = {
    "description": """Conduct a comprehensive, market-aligned skills analysis for {course}.

Your analysis must include:

1. COMPREHENSIVE SKILL MAPPING
- Foundation Skills: Core concepts every beginner must master
- Professional Skills: Job-ready competencies for entry-level positions
- Advanced Skills: Senior-level expertise and specialization areas
- Future Skills: Emerging competencies for career longevity

2. MARKET INTELLIGENCE
- Current Demand: Job posting analysis and hiring trends
- Salary Benchmarks: Compensation by skill level and geography
- Growth Projections: 3-5 year outlook for the field
- Skill Gaps: Where supply doesn't meet demand

3. LEARNING PATHWAY DESIGN
- Prerequisite Analysis: What learners need before starting
- Skill Dependencies: Which skills build upon others
- Time-to-Competency: Realistic learning timelines
- Milestone Markers: How to measure progress

4. CERTIFICATION & VALIDATION
- Industry Certifications: Most valuable credentials to pursue
- Portfolio Requirements: What projects demonstrate competency
- Interview Preparation: Technical skills commonly tested
- Continuous Learning: How to stay current post-completion

Use the skill_market_research tool to gather current market data.""",
    "expected_output": """A comprehensive skills analysis document containing:
1. Executive Summary (2-3 paragraphs)
2. Detailed Skills Taxonomy (Foundation, Professional, Advanced, Future)
3. Market Analysis with data and trends
4. Learning Pathway Recommendations
5. Certification and Validation Framework
6. Career Progression Opportunities
7. Next Steps for Curriculum Development

The output should be detailed enough to guide the creation of a professional-grade curriculum.""",
}

CONTENT_TASK = {
    "description": """Create exceptional, comprehensive educational content for {course} that transforms learners from
beginners to job-ready professionals.

CONTENT CREATION REQUIREMENTS:

1. COMPREHENSIVE COVERAGE
- Conceptual Foundation: Core principles explained with real-world analogies
- Technical Implementation: Step-by-step guides with code examples
- Practical Projects: 4-6 progressive projects from basic to portfolio-worthy
- Industry Context: Current best practices and emerging trends
- Troubleshooting Guide: Common issues and debugging strategies

2. LEARNING EXPERIENCE DESIGN
- Multiple Learning Modalities: Visual, auditory, kinesthetic approaches
- Progressive Complexity: Each section builds naturally on previous knowledge
- Immediate Application: Every concept followed by hands-on practice
- Real-World Relevance: Examples from actual industry scenarios
- Engagement Elements: Stories, case studies, and memorable examples

3. PRACTICAL PROJECT PORTFOLIO

Project 1 - Foundation Builder (Week 1-2)
- Basic implementation showcasing core concepts
- Clear learning objectives and success criteria
- Extension challenges for advanced learners

Project 2 - Skill Integrator (Week 3-4)
- Combines multiple concepts in realistic scenario
- Includes decision-making and problem-solving
- Introduces industry tools and workflows

Project 3 - Professional Application (Week 5-6)
- Industry-standard complexity and requirements
- Performance optimization and best practices
- Testing, documentation, and deployment

Project 4 - Portfolio Capstone (Week 7-8)
- Showcase-worthy project for job applications
- End-to-end development lifecycle
- Presentation and communication components

Use the learning_material_research tool to gather examples and resources.""",
    "expected_output": """A comprehensive educational content package including:

1. Complete Course Content (8-10 major modules)
   - Detailed explanations with examples
   - Progressive skill-building exercises
   - Integration checkpoints and reviews

2. Practical Project Portfolio (4 complete projects)
   - Project specifications and requirements
   - Step-by-step implementation guides
   - Extension challenges and variations

3. Career Preparation Materials
   - Interview question bank with answers
   - Portfolio presentation templates
   - Industry networking strategies

4. Resource Library
   - Curated reading lists and references
   - Tool recommendations and comparisons
   - Community and learning platforms

The content should be immediately usable for self-study or instructor-led training.""",
}

QUIZ_TASK = {
    "description": """Design a sophisticated, multi-dimensional assessment system for {course}.

ASSESSMENT DESIGN REQUIREMENTS:

1. COMPREHENSIVE EVALUATION FRAMEWORK
- Knowledge Assessment: Understanding of core concepts and principles
- Application Testing: Ability to apply concepts to new situations
- Analysis Challenges: Problem-solving and critical thinking skills
- Synthesis Projects: Creating solutions and combining multiple concepts
- Evaluation Scenarios: Judging quality and making professional decisions

2. MULTI-LEVEL DIFFICULTY PROGRESSION

Foundation Level (Questions 1-10)
- Core concept recognition and understanding
- Basic terminology and definitions
- Simple application of fundamental principles
- Success Rate Target: 80-90% for course completers

Professional Level (Questions 11-20)
- Real-world scenario problem-solving
- Tool selection and methodology decisions
- Integration of multiple concepts
- Success Rate Target: 70-80% for job-ready learners

Expert Level (Questions 21-30)
- Complex system design and architecture
- Performance optimization and trade-off analysis
- Leadership and strategic decision-making
- Success Rate Target: 60-70% for senior practitioners

3. ADVANCED QUESTION DESIGN
- Scenario-Based Questions (40% of assessment)
- Multi-Select Questions (25% of assessment)
- Analytical Questions (25% of assessment)
- Strategic Questions (10% of assessment)

Use the assessment_research tool to gather sample questions and industry standards.""",
    "expected_output": """A comprehensive assessment package containing:

1. Primary Assessment (30 questions)
   - 10 Foundation + 10 Professional + 10 Expert level
   - Multiple question types with realistic scenarios
   - Progressive difficulty and comprehensive coverage
   - Each multiple-choice question lists options A) to D) and states the correct answer

2. Complete Answer Key with Explanations
   - Detailed rationale for each correct answer
   - Analysis of why other options are incorrect
   - Learning points and concept reinforcement
   - References to specific content areas

3. Performance Analysis Framework
   - Scoring rubric and interpretation guide
   - Skill gap identification methodology
   - Benchmark data and comparison metrics
   - Career readiness assessment criteria

4. Personalized Learning Recommendations
   - Adaptive feedback based on performance patterns
   - Specific improvement strategies for each skill area
   - Next-step learning pathway suggestions
   - Advanced challenge options for high performers

The assessment should serve as a capstone evaluation that learners can use to
validate their readiness for professional roles in {course}.""",
}


def build_crew(course: str) -> tuple[Crew, list[Task]]:
    """A fresh crew for one request: agents, tools and tasks are never shared between requests."""
    llm = get_llm()
    skills_research = ResearchTool(
        name="skill_market_research",
        description=(
            "Finds the skills a subject requires today: industry requirements, career paths and "
            "certifications, job-market demand and salary trends. Input: the course subject."
        ),
        queries=[
            "{course} essential skills {year} industry requirements",
            "{course} career path roadmap certification",
            "{course} job market demand salary trends",
        ],
    )
    material_research = ResearchTool(
        name="learning_material_research",
        description=(
            "Finds tutorials, project ideas and advanced guides for a subject on the web, plus a short "
            "Wikipedia overview. Input: the course subject."
        ),
        queries=["{course} tutorial", "{course} projects", "{course} advanced guide"],
        with_wikipedia=True,
    )
    assessment_research = ResearchTool(
        name="assessment_research",
        description="Finds interview questions and assessment examples for a subject. Input: the course subject.",
        queries=["{course} interview questions", "{course} assessment"],
    )

    def agent(profile: dict, tool: ResearchTool) -> Agent:
        return Agent(
            role=profile["role"],
            goal=profile["goal"].replace("{course}", course),
            backstory=profile["backstory"],
            tools=[tool],
            llm=llm,
            verbose=False,
            memory=False,  # keeps what one visitor asked out of the next visitor's course
            allow_delegation=False,
            max_iter=5,
        )

    curriculum_designer = agent(CURRICULUM_DESIGNER, skills_research)
    content_writer = agent(CONTENT_WRITER, material_research)
    quiz_maker = agent(QUIZ_MAKER, assessment_research)

    skills_task = Task(
        name="skills_analysis",
        description=SKILLS_TASK["description"],
        expected_output=SKILLS_TASK["expected_output"],
        agent=curriculum_designer,
    )
    content_task = Task(
        name="course_content",
        description=CONTENT_TASK["description"],
        expected_output=CONTENT_TASK["expected_output"],
        agent=content_writer,
        context=[skills_task],
    )
    quiz_task = Task(
        name="quiz",
        description=QUIZ_TASK["description"],
        expected_output=QUIZ_TASK["expected_output"],
        agent=quiz_maker,
        context=[content_task],
    )
    crew = Crew(
        agents=[curriculum_designer, content_writer, quiz_maker],
        tasks=[skills_task, content_task, quiz_task],
        verbose=False,
        process="sequential",
    )
    return crew, [skills_task, content_task, quiz_task]


def run_crew(crew: Crew, course: str) -> None:
    """Run the crew on its own thread, so a stuck call cannot hold the request forever."""
    outcome: dict = {}

    def work():
        try:
            outcome["result"] = crew.kickoff(inputs={"course": course})
        except Exception as exc:
            outcome["error"] = exc

    worker = threading.Thread(target=work, name="course-generation", daemon=True)
    worker.start()
    worker.join(GENERATION_TIME_LIMIT_SECONDS)
    if worker.is_alive():
        raise GenerationTimeout
    if "error" in outcome:
        raise outcome["error"]


def section_text(task: Task) -> str:
    output = getattr(task, "output", None)
    return str(getattr(output, "raw", "") or "").strip()


def generate_course(course: str) -> dict:
    """Run the three agents and collect their sections. Keeps what was produced when a later step fails."""
    crew, tasks = build_crew(course)
    failure = None
    try:
        run_crew(crew, course)
    except GenerationTimeout:
        failure = "ran out of time"
    except Exception:
        log.exception("Course generation for '%s' failed", course)
        failure = "failed"
    if failure:
        log.warning(
            "Course generation for '%s' %s after finishing %d of 3 sections",
            course,
            failure,
            sum(bool(section_text(task)) for task in tasks),
        )

    sections = [section_text(task) for task in tasks]
    if not any(sections):
        if failure == "ran out of time":
            raise GenerationTimeout
        raise GenerationError("The course could not be generated. Please try again in a moment.")
    note = "This section could not be generated this time. Please try again."
    return {
        "course": course,
        "generated_at": datetime.now().isoformat(),
        "skills_analysis": sections[0] or note,
        "content": sections[1] or note,
        "quiz": sections[2] or note,
        "complete": all(sections),
    }


# ------------------------------------------------------------------ routes
@app.get("/")
def root():
    return {"message": "✅ AI Curriculum Backend is running successfully!"}


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "course-guidance",
        "model_configured": bool(GEMINI_KEY),
        "search_configured": bool(TAVILY_KEY),
        "generations_running": _slots.running,
    }


UNSAFE_CHARACTERS = re.compile(r"[{}<>\\\x00-\x1f\x7f]")  # template braces, markup, backslash, control characters


@app.post("/generate/course")
def generate_course_api(payload: CourseRequest, request: Request):
    if not allow_request(client_ip(request)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests. Each course takes a few minutes to prepare; please try again later.",
        )
    course = payload.course.strip()
    if not 2 <= len(course) <= MAX_COURSE_LENGTH or UNSAFE_CHARACTERS.search(course):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"course must be 2-{MAX_COURSE_LENGTH} characters and may not contain {{ }} < > \\ or control characters.",
        )
    if not GEMINI_KEY:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The generator is not configured: GEMINI_KEY is missing."
        )
    if not _slots.acquire():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"{MAX_CONCURRENT_GENERATIONS} courses are already being generated. Please try again in a few minutes.",
        )
    try:
        return generate_course(course)
    except GenerationError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    except GenerationTimeout as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, "The course took too long to generate. Please try again."
        ) from exc
    finally:
        _slots.release()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
