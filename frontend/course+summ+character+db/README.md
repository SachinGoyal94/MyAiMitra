# MyAiMitra frontend

The Next.js 15 (App Router, TypeScript, Tailwind 4, shadcn/ui) app that puts the seven backend
services in one place. It has no database of its own: accounts live in the Chatbot backend,
characters in Persona Flow.

## Pages

| Page | What it does | Backend it talks to |
| --- | --- | --- |
| `/` | log in or register, then chat; the engine menu is filled from the backend's `/models` | Chatbot, directly from the browser |
| `/character-chat` | create characters and talk to them | Persona Flow, through `/api/*` routes |
| `/summarizer` | summarize a web page or a YouTube video, write a blog from it | Summarizer, directly |
| `/course-guidance` | generate a course (skills, content, quiz) | Course Guidance, directly |
| `/db-chat`, `/database-chat` | ask a MySQL database questions | Database Speaks, through `/api/database-chat` |
| `/flowchart-generator` | make a flowchart from a description | Flowchart Maker, directly |

Pages that call a backend directly need that backend to allow the page's origin (`CORS_ORIGINS`
on the service; `*` is the default). The `/api/*` routes in `src/app/api` are thin proxies: they
add a 60-second timeout, pass on the visitor's login token and return the backend's message as `error`.

## Setup

```bash
npm install
copy .env.example .env.local     # Linux/macOS: cp .env.example .env.local
npm run dev                      # http://localhost:3000
```

`.env.local` holds the six backend URLs:

| Variable | Points at |
| --- | --- |
| `NEXT_PUBLIC_MAIN_APP_URL` | Chatbot |
| `NEXT_PUBLIC_PERSONA_FLOW_URL` | Persona Flow |
| `NEXT_PUBLIC_SUMMARIZER_URL` | Summarizer |
| `NEXT_PUBLIC_COURSE_GUIDANCE_URL` | Course Guidance |
| `NEXT_PUBLIC_DB_CHAT_URL` | Database Speaks |
| `NEXT_PUBLIC_FLOWCHART_URL` | Flowchart Maker |

These values are inlined into the browser bundle at build time: set them before `npm run build`.

## Scripts

```bash
npm run dev      # development server
npm run build    # production build (type errors fail the build)
npm run start    # serve the production build
npm run lint     # ESLint
```

## Layout

```
src/app/<page>/page.tsx       one folder per page
src/app/api/*/route.ts        proxies to the backends
src/components/ui/            shadcn/ui components
src/config/backend_urls.ts    reads the NEXT_PUBLIC_* variables
src/lib/auth.ts               the stored login token
src/lib/backend.ts            shared proxy helper (timeout, token, errors)
```
