---
title: Summarizer Backend
emoji: 🚀
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
---

# Summarizer Backend

Summaries of web pages and YouTube videos, and blog posts written from them, in the language the visitor picks.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/summarize/web?url=&lang=` | summary of a web page |
| GET | `/summarize/youtube?url=&lang=` | summary of a video's transcript |
| GET | `/generate-blog/web?url=&lang=&summary=` | a blog post; from the given summary, or straight from the page when none is given |
| GET | `/generate-blog/youtube?url=&lang=&summary=` | the same for a video |
| GET | `/health` | status and where transcripts come from |

Each request is one model call, which keeps it well inside the browser's 30-second limit. `lang` is a
language code (`en`, `hi`, `pt-br`): the language of the transcript where available and of the text written.

## How it stays safe

The page to summarize is chosen by the visitor, so the address is checked before anything is sent to it:
only public `http(s)` addresses, every redirect hop checked again, and the connection is verified. TLS
verification is on (it used to be off). A non-ASCII page is decoded correctly, scripts and styles are
dropped, and what is handed to the model is capped.

## Settings

`GEMINI_KEY` is required for use. `RAPIDAPI_KEY` is optional: with it, transcripts come from the
RapidAPI provider first and from YouTube directly as a fallback; without it, YouTube directly.

## Run and test

```bash
uvicorn main:app --port 8003     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
