"""Persona Flow API: characters with their own personality and chat history.

Run locally:            uvicorn main:app --port 8002
Interactive API docs:   /docs
"""

import os

# Usage traces go to crewAI's telemetry service unless this is set, so it must
# come before crewAI is imported: what people tell their characters is private.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

import logging
from contextlib import asynccontextmanager

from auth import require_user_id
from config import (
    AUTH_REQUIRED,
    CORS_ORIGINS,
    GEMINI_KEY,
    GEMINI_MODEL,
    LOG_LEVEL,
    MAX_HISTORY_TURNS,
    MAX_MESSAGE_LENGTH,
    SECRET_KEY,
)
from crewai import LLM, Agent, Crew, Task
from crewai.tools import BaseTool
from database_persona import SessionLocal, init_db
from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_google_genai import ChatGoogleGenerativeAI
from models_persona import PersonaFlow, PersonaMessage
from models_user import Users
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("persona_flow")

VALID_MODES = ("auto", "custom")
MAX_NAME_LENGTH = 100
MAX_TONE_LENGTH = 50
MAX_PROMPT_LENGTH = 4000


class ModelError(Exception):
    """The model could not produce a usable answer."""


class ModelNotConfiguredError(ModelError):
    pass


# ------------------------------------------------------------------ model access
_llm: LLM | None = None
_chat_llm: ChatGoogleGenerativeAI | None = None


def get_llm() -> LLM:
    """CrewAI model used for the conversation (created once, on first use)."""
    global _llm
    if not GEMINI_KEY:
        raise ModelNotConfiguredError("GEMINI_KEY is not set")
    if _llm is None:
        _llm = LLM(model=f"gemini/{GEMINI_MODEL}", api_key=GEMINI_KEY)
    return _llm


def get_chat_llm() -> ChatGoogleGenerativeAI:
    global _chat_llm
    if not GEMINI_KEY:
        raise ModelNotConfiguredError("GEMINI_KEY is not set")
    if _chat_llm is None:
        _chat_llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, google_api_key=GEMINI_KEY, timeout=60)
    return _chat_llm


class CharacterToolInput(BaseModel):
    query: str


class CharacterTool(BaseTool):
    """Tells the agent which character it is playing.

    One instance is created per request. The previous module-level instance
    kept the "current character" in global variables, so two people chatting
    at the same time could be answered with each other's character notes.
    """

    name: str = "character_information"
    description: str = "Provides the personality and behaviour of the character you are playing."
    args_schema: type[BaseModel] = CharacterToolInput
    character_name: str = ""
    summary: str = ""

    def _run(self, query: str) -> str:
        if self.summary:
            return f"Character: {self.character_name}\nSummary: {self.summary}\nAnswer for '{query}':"
        return f"Character: {self.character_name}\nNo personality notes are available; stay in character.\nAnswer for '{query}':"


def generate_character_summary(character_name: str, tone: str) -> str:
    """Personality profile for a character described only by name ("auto" mode)."""
    prompt = f"Generate a concise personality profile for {character_name} in {tone} tone. Reply with the profile only."
    response = get_chat_llm().invoke(prompt)
    return str(getattr(response, "content", response)).strip()


def run_character_chat(persona: PersonaFlow, context_text: str, user_message: str) -> str:
    """Answer one message in character. Raises ModelError when the model fails."""
    tool = CharacterTool(character_name=persona.character_name, summary=persona.summary or "")
    agent = Agent(
        role=f"{persona.character_name}",
        goal=f"Reply authentically as {persona.character_name}",
        backstory=persona.summary or f"You are {persona.character_name}. You always stay in character.",
        tools=[tool],
        llm=get_llm(),
        verbose=False,
        memory=False,
        allow_delegation=False,
        max_iter=3,
    )
    task = Task(
        description=(
            f"You are {persona.character_name}.\n"
            f"Your tone: {persona.tone}\n\n"
            f"Conversation so far:\n{context_text}\n\n"
            f"Now the user says: {user_message}\n\n"
            f"Reply as {persona.character_name}, keeping the same tone. Reply with the message only."
        ),
        expected_output=f"A {persona.tone}-style reply from {persona.character_name}",
        tools=[tool],
        agent=agent,
    )
    try:
        result = Crew(agents=[agent], tasks=[task]).kickoff()
    except ModelError:
        raise
    except Exception as exc:
        log.exception("Conversation with '%s' failed", persona.character_name)
        raise ModelError("The character could not answer") from exc

    response_text = str(getattr(result, "raw", None) or "").strip() or str(result).strip()
    if not response_text:
        raise ModelError("The character returned an empty answer")
    return response_text


# ------------------------------------------------------------------ app
@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if AUTH_REQUIRED and not SECRET_KEY:
        log.error("AUTH_REQUIRED is on but SECRET_KEY is not set: every request will be rejected.")
    log.info("Persona Flow started (token auth %s)", "required" if AUTH_REQUIRED else "optional")
    yield


app = FastAPI(title="Persona Flow API", version="2.0", lifespan=lifespan)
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
    return JSONResponse(status_code=500, content={"error": "Internal server error", "detail": "Internal server error"})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Errors carry both keys: `error` as this API always did, `detail` as FastAPI clients expect."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "detail": exc.detail},
        headers=exc.headers,
    )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _persona_or_404(db: Session, user_id: int, persona_id: int) -> PersonaFlow:
    persona = db.query(PersonaFlow).filter(PersonaFlow.id == persona_id, PersonaFlow.user_id == user_id).first()
    if persona is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Persona not found for this user")
    return persona


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = "up"
    except Exception:
        log.exception("Database health check failed")
        database = "down"
    return {
        "status": "healthy" if database == "up" else "degraded",
        "service": "persona-microservice",
        "database": database,
        "model_configured": bool(GEMINI_KEY),
    }


# ------------------------------------------------------------------ identity
@app.get("/get_user_id/{username}")
def get_user_id(username: str, request: Request, db: Session = Depends(get_db)):
    user = db.query(Users).filter(Users.username == username).first()
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    require_user_id(request, db, username=username)
    return {"user_id": user.id, "username": user.username}


# ------------------------------------------------------------------ characters
@app.post("/set_character/")
def set_character(
    request: Request,
    username: str = Form(...),
    mode: str = Form(...),  # 'auto' or 'custom'
    character_name: str = Form(...),
    custom_prompt: str | None = Form(None),  # only used in custom mode
    tone: str = Form("neutral"),
    db: Session = Depends(get_db),
):
    user_id = require_user_id(request, db, username=username.strip())
    if user_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    character_name = character_name.strip()
    if mode not in VALID_MODES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid mode. Must be 'auto' or 'custom'.")
    if not character_name or len(character_name) > MAX_NAME_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Character name must be 1-{MAX_NAME_LENGTH} characters.")
    tone = tone.strip()[:MAX_TONE_LENGTH] or "neutral"
    custom_prompt = (custom_prompt or "").strip()
    if len(custom_prompt) > MAX_PROMPT_LENGTH:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"custom_prompt is too long (max {MAX_PROMPT_LENGTH} characters)."
        )

    if mode == "custom":
        if not custom_prompt:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "custom_prompt required for custom mode")
        summary = custom_prompt
    else:
        try:  # a character without a personality is still usable, so do not fail creation
            summary = generate_character_summary(character_name, tone)
        except Exception:
            log.exception("Could not generate a personality for '%s'", character_name)
            summary = ""

    persona = PersonaFlow(user_id=user_id, character_name=character_name, mode=mode, tone=tone, summary=summary)
    db.add(persona)
    db.commit()
    db.refresh(persona)
    return {
        "success": True,
        "character_id": persona.id,
        "character_name": persona.character_name,
        "tone": persona.tone,
    }


@app.get("/user/{user_id}/characters")
def get_user_characters(user_id: int, request: Request, db: Session = Depends(get_db)):
    user_id = require_user_id(request, db, user_id=user_id)
    personas = (
        db.query(PersonaFlow)
        .filter(PersonaFlow.user_id == user_id)
        .order_by(PersonaFlow.created_at.desc(), PersonaFlow.id.desc())
        .all()
    )
    message_counts: dict[int, int] = {}
    if personas:
        rows = (
            db.query(PersonaMessage.persona_id, func.count(PersonaMessage.id))
            .filter(PersonaMessage.persona_id.in_([p.id for p in personas]))
            .group_by(PersonaMessage.persona_id)
            .all()
        )
        message_counts = dict(rows)

    return {
        "user_id": user_id,
        "total_characters": len(personas),
        "characters": [
            {
                "persona_id": persona.id,
                "character_name": persona.character_name,
                "mode": persona.mode,
                "tone": persona.tone,
                "summary": persona.summary,
                "created_at": persona.created_at.isoformat(),
                "message_count": message_counts.get(persona.id, 0),
            }
            for persona in personas
        ],
    }


# ------------------------------------------------------------------ conversation
@app.post("/chat/")
def chat(
    request: Request,
    user_id: int = Form(...),
    persona_id: int = Form(...),
    user_message: str = Form(...),
    max_history: int = Form(20),
    db: Session = Depends(get_db),
):
    require_user_id(request, db, user_id=user_id)
    user_message = user_message.strip()
    if not user_message:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Message cannot be empty.")
    if len(user_message) > MAX_MESSAGE_LENGTH:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Message is too long (max {MAX_MESSAGE_LENGTH} characters).")
    turns = min(max(max_history, 1), MAX_HISTORY_TURNS)

    persona = _persona_or_404(db, user_id, persona_id)
    history = (
        db.query(PersonaMessage)
        .filter(PersonaMessage.persona_id == persona_id)
        .order_by(PersonaMessage.created_at.desc(), PersonaMessage.id.desc())
        .limit(turns)
        .all()
    )
    context_text = "\n".join(f"{m.sender}: {m.message}" for m in reversed(history))

    try:
        response_text = run_character_chat(persona, context_text, user_message)
    except ModelNotConfiguredError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The character service is not configured.") from None
    except ModelError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The character could not answer. Please try again.") from None

    # created_at only has whole-second precision; ids keep the pair in order.
    db.add(PersonaMessage(persona_id=persona_id, sender="user", message=user_message))
    db.add(PersonaMessage(persona_id=persona_id, sender="agent", message=response_text))
    db.commit()
    return {
        "persona_id": persona_id,
        "character_name": persona.character_name,
        "response": response_text,
    }


@app.get("/history/{user_id}/{persona_id}")
def get_history(user_id: int, persona_id: int, request: Request, db: Session = Depends(get_db)):
    require_user_id(request, db, user_id=user_id)
    persona = _persona_or_404(db, user_id, persona_id)
    messages = (
        db.query(PersonaMessage)
        .filter(PersonaMessage.persona_id == persona_id)
        .order_by(PersonaMessage.created_at.asc(), PersonaMessage.id.asc())
        .all()
    )
    return {
        "persona_id": persona_id,
        "character_name": persona.character_name,
        "user_id": user_id,
        "message_count": len(messages),
        "messages": [
            {"sender": m.sender, "message": m.message, "created_at": m.created_at.isoformat()} for m in messages
        ],
    }


@app.delete("/character/{persona_id}")
def delete_character(persona_id: int, request: Request, user_id: int = Form(...), db: Session = Depends(get_db)):
    require_user_id(request, db, user_id=user_id)
    persona = _persona_or_404(db, user_id, persona_id)
    character_name = persona.character_name

    db.query(PersonaMessage).filter(PersonaMessage.persona_id == persona_id).delete(synchronize_session=False)
    db.delete(persona)
    db.commit()
    return {
        "success": True,
        "message": f"Character '{character_name}' deleted successfully",
        "deleted_persona_id": persona_id,
    }


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
