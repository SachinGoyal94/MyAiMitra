"""Chat models for the /ask endpoint.

``MODELS`` maps the model id sent by the frontend to its provider. Only ids
listed there can be requested; add new ids here when a provider releases them
(and remove the ones a provider retires - a retired id fails at request time).
"""

import logging

from config import GEMINI_KEY, GROQ_KEY, OLLAMA_BASE_URL, OLLAMA_ENABLED
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama

log = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 90

MODELS: dict[str, str] = {
    # default model sent by the frontend
    "gemini-3.1-flash-lite-preview": "gemini",
    "gemini-2.5-flash-lite": "gemini",
    "openai/gpt-oss-20b": "groq",
    "openai/gpt-oss-120b": "groq",
}
# Only offered when OLLAMA_ENABLED is set: they need a reachable Ollama server.
OLLAMA_MODELS: dict[str, str] = {
    "llama3.2:latest": "ollama",
    "gemma3:1b": "ollama",
}

SYSTEM_PROMPT = """You are a helpful AI assistant with access to our conversation history.

IMPORTANT INSTRUCTIONS:
- Use the conversation history to provide contextual and relevant responses
- Reference previous messages when appropriate (e.g., "As we discussed earlier...")
- Maintain consistency with information shared in previous exchanges
- Build upon previous topics naturally
- If the user refers to something from earlier, acknowledge and respond appropriately
- Keep your responses conversational and show that you remember our chat

The conversation history shows our previous exchanges in chronological order."""


class ModelError(Exception):
    """Base class for model selection problems."""


class UnknownModelError(ModelError):
    def __init__(self, model: str):
        super().__init__(f"Unknown engine: '{model}'.")
        self.model = model


class ModelNotConfiguredError(ModelError):
    def __init__(self, setting: str):
        super().__init__(setting)
        self.setting = setting


def _gemini(model: str):
    if not GEMINI_KEY:
        raise ModelNotConfiguredError("GEMINI_KEY")
    return ChatGoogleGenerativeAI(model=model, google_api_key=GEMINI_KEY, timeout=REQUEST_TIMEOUT_SECONDS)


def _groq(model: str):
    if not GROQ_KEY:
        raise ModelNotConfiguredError("GROQ_KEY")
    return ChatGroq(model=model, api_key=GROQ_KEY, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=2)


def _ollama(model: str):
    return ChatOllama(model=model, base_url=OLLAMA_BASE_URL, timeout=REQUEST_TIMEOUT_SECONDS)


_PROVIDERS = {"gemini": _gemini, "groq": _groq, "ollama": _ollama}


def available_models() -> dict[str, str]:
    """Model ids currently accepted by /ask, mapped to their provider."""
    models = dict(MODELS)
    if OLLAMA_ENABLED:
        models.update(OLLAMA_MODELS)
    return models


def get_chain(model: str):
    """Model id -> callable chat chain that returns the answer as text.

    Raises UnknownModelError for ids outside the registry and
    ModelNotConfiguredError when the provider's API key is missing.
    """
    provider = available_models().get(model)
    if provider is None:
        raise UnknownModelError(model)
    return _PROVIDERS[provider](model) | StrOutputParser()


def format_chat_history(chat_history: list[dict]) -> list[BaseMessage]:
    """Turn stored (question, answer) pairs into chat messages, oldest first."""
    messages: list[BaseMessage] = []
    for chat in chat_history:
        if chat.get("question"):
            messages.append(HumanMessage(content=chat["question"]))
        if chat.get("answer"):
            messages.append(AIMessage(content=chat["answer"]))
    return messages


def invoke_with_history(chain, question: str, chat_history: list[dict]) -> str:
    """Ask the model one question with the given history as context.

    Any provider or network error propagates to the caller, which turns it
    into an error response instead of storing an empty answer.
    """
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        *format_chat_history(chat_history),
        HumanMessage(content=question),
    ]
    response = chain.invoke(messages)
    return str(response).strip()
