---
title: Persona_Flow Backend
sdk: docker
app_port: 7860
pinned: false
---

# Persona Flow Backend

Characters with their own personality, and a conversation with each of them. The frontend reaches it
through its `/api/*` routes.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/get_user_id/{username}` | the id the Chatbot gave this account |
| POST | `/set_character/` | create a character: `username`, `mode` (`auto` or `custom`), `character_name`, `custom_prompt`, `tone` |
| GET | `/user/{user_id}/characters` | the account's characters with message counts, newest first |
| POST | `/chat/` | say something to a character: `user_id`, `persona_id`, `user_message`, `max_history` |
| GET | `/history/{user_id}/{persona_id}` | the conversation, oldest first |
| DELETE | `/character/{persona_id}` | delete a character and its conversation |
| GET | `/health` | status, database and configuration |

In `auto` mode the personality is written by the model from the name and tone alone; if that fails the
character is still created and simply has no notes. Every request gets its own agent, so two people
chatting at the same time are never answered with each other's character.

## Settings

`GEMINI_KEY` and `DATABASE_URL_ONLINE` are required for use. With `AUTH_REQUIRED=true` every request must
carry the visitor's login token and may only touch that visitor's own characters; the frontend already
sends the token, so switching it on needs no frontend change, but `SECRET_KEY` must then be the same value
as on the Chatbot. Without `AUTH_REQUIRED` the service trusts the `user_id` in the request, as it always did.

## Run and test

```bash
uvicorn main:app --port 8002     # from this folder
python -m pytest tests             # no network, no model calls
```

Settings come from the `.env` at the repository root; `.env.example` there lists every variable.
`requirements.in` lists what this service imports, `requirements.txt` is its generated lock file.
