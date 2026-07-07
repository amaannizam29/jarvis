# JarvisOS

> **⚠️ BETA** — This is an experimental personal-assistant stack. Expect rough
> edges. Several integrations (Gemini Live, ElevenLabs, SteamCMD, Google OAuth,
> screen awareness) depend on your own API keys and machine, and may need
> tweaking. Use at your own risk, especially the PC-control features.

A self-hosted AI assistant: a web HUD, voice, persistent memory, a tool-using
agent, a career copilot, goal tracking, and a Windows control agent — running
on your own machine via Docker. Primary LLM is NVIDIA NIM's free tier, with
automatic fallback to Groq / OpenAI / Gemini.

---

## Features

- **Conversational agent** — 28 tools, multi-step reasoning, web search, vision.
- **Multi-provider LLM** — NVIDIA NIM primary, automatic fallback to Groq,
  OpenAI, and Gemini. Set a Groq key and it becomes primary (fast + free).
- **Memory** — pgvector semantic recall plus a knowledge graph of structured
  facts (subject / predicate / object) extracted from conversations.
- **Voice** — local Whisper (in) + Piper/Edge/ElevenLabs (out), wake word, and
  optional Gemini Live real-time mode (~0.5s).
- **Specialist roles** — delegate subtasks to researcher, coder, career,
  analyst, writer, planner, tutor, critic, or ops personas.
- **Career OS** — job search (Germany's Arbeitsagentur API), CV skill scoring,
  cover-letter drafting, application tracking.
- **Goals / OKRs** — objectives → key results → actions with progress rollup,
  morning plan and evening review over Telegram.
- **Screen awareness** (PC agent) — periodic screen capture, "stuck" detection,
  activity log, proactive nudges.
- **Authority gating** (PC agent) — destructive actions require confirmation,
  with pause/resume, audit log, and auto-approve learning.
- **PC control** (Windows, via Telegram) — files, apps, browser, screenshots,
  reminders, Steam/Epic, WhatsApp, system stats.
- **Multi-machine** — run the PC agent on several machines; each registers as a
  sidecar the brain can see.
- **Workflows** — n8n bundled; the agent can trigger workflows by webhook.
- **Iron-Man-style HUD** — reactive canvas core driven by live audio, camera
  vision, file drop, and dashboards for jobs, applications, briefing, goals.

---

## Architecture

```
You ── browser HUD / Telegram / phone
        │
        ▼
  FastAPI backend  (the brain)
   • LLM router with fallback        • Career / University / Research agents
   • Tool-using agent loop (28)      • Goals + scheduler (briefing, job hunt)
   • Vector + knowledge-graph memory • Authority + audit
        │                                   │
        ▼                                   ▼
  Postgres (pgvector) + Redis         PC Agent(s) on your machine(s)
        │                              • files, apps, browser, screenshots
        ▼                              • Steam, WhatsApp, reminders
      n8n (workflows)                  • screen awareness, authority gating
```

The backend runs in Docker. The PC agent is a standalone Python script you run
on each Windows machine you want Jarvis to control.

---

## Quick start

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop) (running)
- A free [NVIDIA NIM API key](https://build.nvidia.com) (or a Groq key)

### Backend + HUD (Docker)
```bash
git clone https://github.com/YOUR_USERNAME/jarvisos.git
cd jarvisos
cp .env.example .env          # then edit .env and add at least NVIDIA_API_KEY
docker-compose up -d --build
```
Open the HUD at <http://localhost:3000>.

Check it came up:
```bash
docker-compose logs backend | grep "startup diagnostics" -A6
```

### PC agent (optional, Windows)
Controls your machine over Telegram. Needs a bot from
[@BotFather](https://t.me/BotFather).
```powershell
cd pc_agent
pip install -r requirements.txt
playwright install chromium
copy pc_agent_config.example.json pc_agent_config.json   # then edit it
python agent.py
```

---

## Configuration

All backend config lives in `.env` (copy from `.env.example`). The only required
value is one LLM key (`NVIDIA_API_KEY` or `GROQ_API_KEY`). Everything else is
optional and degrades gracefully when blank:

| Want | Set |
|------|-----|
| Faster/free fallback LLM | `GROQ_API_KEY` (becomes primary) |
| Better voice, no key | `TTS_PROVIDER=edge` |
| Premium voice | `ELEVENLABS_API_KEY` + `TTS_PROVIDER=elevenlabs` |
| Real-time voice | `GEMINI_API_KEY` (needs Live access) + `VOICE_MODE=gemini_live` |
| Gmail / Calendar / Drive | Google OAuth `client_secret.json` (personal Gmail) |
| Reliable web search | `BRAVE_API_KEY` (optional; fallbacks work without it) |

See `DOCUMENTATION.md` and `GEMINI_SETUP.md` for detailed setup.

---

## Security notes

- **Never commit `.env`, `client_secret.json`, or `pc_agent_config.json`.**
  They are gitignored. Rotate any key that has ever been pasted anywhere public.
- The PC agent can control your computer. Only allow your own Telegram chat ID
  (`allowed_chat_ids`), and keep authority gating on for destructive actions.

---

## Tech stack

Python / FastAPI · Next.js · PostgreSQL + pgvector · Redis · n8n · Docker ·
Playwright · faster-whisper · Piper · NVIDIA NIM / Groq / OpenAI / Gemini.

---

## License

[MIT](LICENSE). Provided as-is, no warranty. This is a personal/educational
project and is not affiliated with NVIDIA, Google, OpenAI, Groq, or any
trademark holder referenced. "J.A.R.V.I.S." is used as a generic assistant name
for a hobby project.

Checkout More info and my portfolio at LaSahil.in
