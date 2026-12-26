---
title: Chatbot Backend
sdk: docker
app_port: 7860
pinned: false
---

# Chatbot Backend

Accounts, login tokens and a chat that remembers earlier turns. This is the service the frontend's
`MAIN_APP` URL points to; it is the one deployed on Azure (as the `aimitra` app) and on the `MyAiMitra` Space.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/register` | create an account (`username` 3-32 characters, `password` at least 8) |
| POST | `/token` | log in; returns the bearer token the frontend keeps |
| POST | `/ask` | ask a question: `question`, `engine`, `use_history`, `max_history` |
| GET | `/models` | the engines `/ask` accepts (the page builds its menu from this) |
| GET | `/history`, `/history/count` | the signed-in user's earlier questions and answers |
| DELETE | `/history`, `/history/{chat_id}` | clear all of it, or one entry |
| GET | `/health` | status and whether the database answers |

History is limited in the database query (not in Python) and a failed or empty model answer is never stored.

## Settings

`GEMINI_KEY` and `DATABASE_URL_ONLINE` are required for use; `GROQ_KEY` adds the `openai/gpt-oss-*` engines
and `OLLAMA_ENABLED` / `OLLAMA_BASE_URL` add local models. `SECRET_KEY` signs the tokens: set your own in
production. `LOGIN_RATE_LIMIT` and `REGISTER_RATE_LIMIT` are attempts per minute per address (30 and 10).

## Run and test

```bash
uvicorn main:app --port 8000     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
