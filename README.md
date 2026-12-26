# 🚀 NexaGen - Next Generation AI Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)
[![Node.js 20+](https://img.shields.io/badge/node.js-18.18%2B-green.svg)](https://nodejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-orange.svg)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-black.svg)](https://nextjs.org/)

Seven small FastAPI services behind one Next.js app: a chatbot with accounts and history,
characters you can talk to, a summarizer and blog writer, a course generator, a natural-language
SQL assistant, a flowchart maker and an image generator.

## What's inside

| Service | Folder | What it does | Model / provider | Keys it needs |
| --- | --- | --- | --- | --- |
| **Chatbot** | `Backend/Chatbot` | Accounts, login tokens, chat with history. `GET /models` lists its engines | Gemini, Groq, optional Ollama | `GEMINI_KEY`, `GROQ_KEY`, database |
| **Persona Flow** | `Backend/Persona_Flow/backend` | Characters with their own personality and chat history | Gemini (CrewAI) | `GEMINI_KEY`, database |
| **Summarizer** | `Backend/Summarizer/backend` | Summaries of web pages and YouTube videos, blog posts written from them | Gemini | `GEMINI_KEY`, optional `RAPIDAPI_KEY` |
| **Course Guidance** | `Backend/course_gen/backend` | Skills analysis, course content and a 30-question quiz, researched on the web | Gemini (CrewAI), Tavily | `GEMINI_KEY`, optional `TAVILY_KEY` |
| **Database Speaks** | `Backend/DB_Chat` | Questions about the visitor's own MySQL database, answered in plain language | Gemini | `GEMINI_KEY` |
| **Flowchart Maker** | `Backend/flowchart_maker/mycode` | A flowchart page from a plain-language description | Gemini (CrewAI) | `GEMINI_KEY` |
| **Image Generator** | `Backend/Image_Generator` | Pictures from a prompt | Bytez | `BYTEZ_API_KEY` |
| **Frontend** | `frontend/course+summ+character+db` | The Next.js app that ties them together | — | backend URLs |

Every service stands on its own: its own code, its own locked dependency list, its own tests,
its own deployment. They share nothing but the `.env` file and the database (Chatbot and Persona Flow).

```mermaid
flowchart LR
    browser[Browser] --> next[Next.js app]
    browser -->|direct, CORS| chatbot[Chatbot]
    browser -->|direct, CORS| summ[Summarizer]
    browser -->|direct, CORS| course[Course Guidance]
    browser -->|direct, CORS| flow[Flowchart Maker]
    next -->|/api/* proxies| persona[Persona Flow]
    next -->|/api/database-chat| dbchat[Database Speaks]
    chatbot --> appdb[(App database\nTiDB / MySQL)]
    persona --> appdb
    dbchat --> userdb[(Visitor's database\nread-only session)]
```

## Requirements

- Python **3.12 or 3.13** (Azure runs the Chatbot on 3.12; the HF Spaces run 3.13)
- Node.js 18.18 or newer
- a MySQL-compatible database with TLS for the app data (TiDB Cloud, for example)
- [uv](https://docs.astral.sh/uv/), only to regenerate the dependency locks

## Getting started

### 1. Backend

```bash
# one virtual environment for the whole repository (on D: if you prefer, as this keeps C: clean)
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate

# everything the seven services and their tests need
pip install -r requirements.txt

# your keys, in ONE file at the root: every service reads it
copy .env.example .env            # Linux/macOS: cp .env.example .env
```

Fill in `.env` (at least `GEMINI_KEY` and `DATABASE_URL_ONLINE`), then start a service from its folder:

```bash
cd Backend/Chatbot
uvicorn main:app --port 8000      # interactive API docs at http://127.0.0.1:8000/docs
```

Local ports the services are documented with: Chatbot 8000, Persona Flow 8002, Summarizer 8003,
Course Guidance 8004, Database Speaks 8005, Flowchart Maker 8006, Image Generator 8007.

Without a key a service still starts: `/health` says what is missing and the endpoint that needs
the key answers `503`.

### 2. Frontend

```bash
cd frontend/course+summ+character+db
npm install
copy .env.example .env.local      # the six NEXT_PUBLIC_*_URL variables: where each backend runs
npm run dev                       # http://localhost:3000
```

The `NEXT_PUBLIC_*` values are baked into the browser bundle at build time, so they must be set
before `npm run build`.

### 3. The app database

Chatbot and Persona Flow create their tables on start-up (`users`, `chat_history`, `persona_flow`,
`persona_messages`), so they can be deployed in any order. The connection must use TLS; the server
certificate is verified automatically without a CA file. For TiDB Cloud the URL looks like
`mysql+pymysql://USER:PASSWORD@HOST:4000/DATABASE`.

## Environment variables

`.env.example` documents every variable with its default. The short version:

| Variable | Used by | Meaning |
| --- | --- | --- |
| `GEMINI_KEY` | all but Image Generator | Google AI Studio key |
| `GROQ_KEY` | Chatbot | for the `openai/gpt-oss-*` engines (`GROQ_API_KEY` also accepted) |
| `TAVILY_KEY` | Course Guidance | web search; without it the agents write from memory |
| `RAPIDAPI_KEY` | Summarizer | transcript provider; without it transcripts come from YouTube directly |
| `BYTEZ_API_KEY` | Image Generator | Bytez key |
| `DATABASE_URL_ONLINE` | Chatbot, Persona Flow | `mysql+pymysql://...` URL of the app database |
| `SECRET_KEY` | Chatbot, Persona Flow | signs login tokens; set a long random value in production |
| `AUTH_REQUIRED` | Persona Flow | `true` = requests must carry the visitor's login token |
| `CORS_ORIGINS` | all backends | `*` (default) or a comma-separated list of origins |
| `LOG_LEVEL` | all | `INFO` by default |
| `RATE_LIMIT` | most services | requests per minute per client address, `0` = off |

## Tests, lint, dependencies

```bash
# every service has its own suite (no network, no model calls: an in-memory database and stand-ins)
cd Backend/Chatbot && python -m pytest tests        # repeat per service folder

ruff check . && ruff format --check .              # lint and formatting, from the repository root
```

Dependencies are pinned per service. `Backend/<service>/requirements.in` lists only what that
service imports; the versions live once in `constraints.in`; `requirements.txt` is the generated
lock (valid for Linux and Windows, Python 3.12 and 3.13) and is what the deployments install.

```bash
# after editing a requirements.in or constraints.in (needs uv on the PATH; any Python 3 runs the script)
python scripts/update_locks.py                 # every lock, or just one: python scripts/update_locks.py Chatbot
```

`requirements.txt` at the root is the lock for development: all seven services plus pytest, httpx and ruff.

## Deployment

Both pipelines run on push to `main`, and both run the service's tests first: a red test never deploys.

- **Hugging Face Spaces** (`.github/workflows/hf_sync.yml`): each of the seven folders is synced to
  its own Space, which builds it with the folder's `Dockerfile` (Python 3.13, port 7860, runs as an
  unprivileged user). Keys and settings go into the Space's *Variables and secrets*.
- **Azure Web App** (`.github/workflows/main_aimitra.yml`): the Chatbot only, Python 3.12, started
  with gunicorn. Settings go into the App Service's environment variables.
- **CI** (`.github/workflows/ci.yml`): lint plus every service's tests, on every push and pull request.

`SECRET_KEY` must be set in each place (Azure for the Chatbot, the `persona-flow-space` for Persona
Flow) and must be the same value in both, otherwise tokens are rejected when `AUTH_REQUIRED` is on.

## How the services protect themselves

- **Visitors' addresses are never trusted blindly.** The Summarizer and Database Speaks only contact
  public addresses (every redirect hop is checked too), so nobody can make them read cloud metadata
  or anything else inside the private network.
- **Database Speaks cannot change data.** It opens a read-only session on the visitor's database,
  caps the question length and stops the agent after a time limit.
- **Rate limits and concurrency caps** on every endpoint that costs money (model calls, web searches).
- **One crew, one request.** CrewAI agents and tasks are built per request, so two visitors never
  share state; CrewAI usage telemetry is switched off.
- **Tokens** are signed with `SECRET_KEY` (bcrypt for passwords); passwords are never logged and
  neither are database credentials.

## License

MIT
