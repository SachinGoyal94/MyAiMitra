---
title: course_gen Backend
sdk: docker
app_port: 7860
pinned: false
---

# Course Guidance Backend

For any subject: a skills analysis with market context, a full course with four projects, and a
30-question quiz with explanations. Three agents work one after the other (design the curriculum,
write the content, set the quiz); each searches the web for material first.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/generate/course` | body `{"course": "subject"}`; returns `course`, `generated_at`, `skills_analysis`, `content`, `quiz`, `complete` |
| GET | `/health` | status, and whether search is configured |

A course takes a few minutes. If a later step fails, the sections that were finished are still returned
and the missing one says so; `complete` tells the two cases apart. Use the page's `GET /health`, never
this endpoint, to check whether the service is up: a generation costs real search and model calls.

## Settings

`GEMINI_KEY` is required for use. `TAVILY_KEY` is optional: without it (or when search is down) the
agents write from their own knowledge. `RATE_LIMIT` (3 per minute per address) and
`MAX_CONCURRENT_GENERATIONS` (2) keep a handful of visitors from queueing minutes of work.

## Run and test

```bash
uvicorn main:app --port 8004     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
