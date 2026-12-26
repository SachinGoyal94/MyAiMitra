---
title: Image_Generator Backend
emoji: 🚀
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
---

# Image Generator Backend

Pictures from a text prompt, drawn by a model on Bytez.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/generate` | body `{"prompt": "...", "model_id": "..."}` (`model_id` optional); the image comes back as base64 |
| GET | `/health` | status and the models allowed |

## Settings

`BYTEZ_API_KEY` is required for use. Only the models named in `IMAGE_MODELS` (comma-separated; default
`stabilityai/stable-diffusion-xl-base-1.0`) may be used, because every image is paid for with the
server's key. `RATE_LIMIT` is 5 requests per minute per address.

## Run and test

```bash
uvicorn main:app --port 8007     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
