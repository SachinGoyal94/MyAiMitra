---
title: flowchart_maker Backend
emoji: 🚀
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
---

# Flowchart Maker Backend

A flowchart, as a self-contained HTML page, from a plain-language description. Three agents work one
after the other (analyse the request, write the logic as Python, tidy that code for drawing), and
pyflowchart turns the code into a chart.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/generate` | body `{"query": "..."}`; returns the id, links, the code and the chart definition |
| GET | `/flowchart/{id}` | the chart as an HTML page |
| GET | `/download/{id}` | the same page as a download |
| GET | `/health` | status and how many charts are being generated |

## Settings

`GEMINI_KEY` is required for use. Charts are stored in `FLOWCHART_DIR` (the Docker image points it at a
writable folder; when the folder cannot be written to, the system temp folder is used) and removed after
`FLOWCHART_TTL_HOURS` (24) or beyond `MAX_STORED_FLOWCHARTS` (500).

## Run and test

```bash
uvicorn main:app --port 8006     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
