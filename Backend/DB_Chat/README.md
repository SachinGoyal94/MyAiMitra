---
title: DB_Chat Backend
sdk: docker
app_port: 7860
pinned: false
---

# Database Speaks Backend

Ask a MySQL database questions in plain language. The connection details belong to the visitor, who
sends them with each request; the frontend reaches this service through `/api/database-chat`.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/chat` | body `query`, `mysql_host`, `mysql_user`, `mysql_password`, `mysql_db`, `mysql_port` |
| GET | `/health` | status and whether the model is configured |

## How it stays safe

- **It cannot change anything.** Every connection is opened as a read-only session, so `UPDATE`,
  `DELETE` and `DROP` fail at the database itself.
- **It only talks to public addresses.** `mysql_host` is resolved and checked first, so the service
  cannot be used to reach cloud metadata or anything else on a private network.
- **Credentials are handled properly.** The connection URL is built with escaping, so passwords with
  `@`, `:`, `/` or `%` work; they are never logged; the connection is closed after the answer.
- **It gives up in time.** One model attempt per step, at most 12 steps or 20 seconds; an agent that ran
  out of time is reported as an error, not returned as an "answer".

## Settings

`GEMINI_KEY` is required for use. `RATE_LIMIT` is 10 requests per minute per address. `ALLOW_PRIVATE_HOSTS=true`
lets it reach non-public addresses, for local use only.

## Run and test

```bash
uvicorn main:app --port 8005     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
