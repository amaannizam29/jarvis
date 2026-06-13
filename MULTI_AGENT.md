# JarvisOS Multi-Agent System

Reference for the multi-agent transformation: architecture, benchmarks, setup, migration.

---

## 1. Architecture

### Request pipeline

```
User (text / voice / camera / file upload)
      |
      v
Frontend HUD  (Next.js, app/page.tsx)
  voice in:  Whisper STT  ->  wake word  ->  barge-in  ->  follow-up context
  voice out: Piper TTS
      |
      |  HTTP  (/agent/chat, /jarvis, /vision, /transcribe, /speak)
      v
FastAPI backend  ----  Telegram brain (telegram_agent.py)
      |
      v
==================  PLANNER  (agents/planner.py)  ==================
      |
  step 1  INTENT CLASSIFICATION   agents/intent.py
          deterministic keyword scoring, ZERO LLM calls (~0 ms)
          returns one agent, or None
      |
  step 2  AGENT SELECTION
      |
   +---------+---------+----------+----------+----------+-----------+-----------+
   | Memory  | Career  | Univ.    | Research | Computer | Comm.     | General   |
   |         |         |          |          |          |           | (fallback |
   |         |         |          |          |          |           |  if None) |
   +----+----+----+----+-----+----+-----+----+-----+----+-----+-----+-----+-----+
        |         |         |          |          |          |           |
  step 3  TOOL EXECUTION  (each agent owns its tools)
        |         |         |          |          |          |           |
   pgvector  careeros  university  research   ->  PC      Gmail /     all tools
   memory    + appagent  tools      tools      Agent     Calendar    (base_agent
   manager   tools                  (search,   (separate (base_agent  tool loop)
                                     memory)   bot)      tools)
        |         |         |          |          |          |           |
  step 4  RESPONSE  ->  (optional Piper TTS)  ->  User
```

### Shared services

```
Ollama (host)      qwen2.5:3b  (brain + tools) | moondream (vision) | nomic-embed-text (768d)
PostgreSQL+pgvector  memory vectors | jobs | applications | assignments | google creds | settings
Redis                cache / transient state
n8n                  workflow automation
```

### The six agents

| Agent | Handles | Backs onto |
|-------|---------|------------|
| Memory | recall, "remember that X", facts about you | pgvector memory manager |
| Career | job search, scoring, "apply to Bosch #3" | careeros + appagent |
| University | lecture summaries, exam prep, formulas, assignment tracking, PDF understanding | university/tools.py |
| Research | read/summarize papers, extract formulas, UAV research | research/tools.py |
| Computer | screenshots, CPU/RAM/GPU/disk, file send, open apps | separate PC Agent (own bot) |
| Communication | email summarize/draft, calendar | base_agent Gmail/Calendar tools |
| General (fallback) | anything unmatched | base_agent full tool loop |

Routing entry points: `/jarvis` (HTTP) and the Telegram brain both call `planner.handle()`. The HUD chat box uses `/agent/chat` (the tool-agent) directly so memory and tasks persist.

### University Copilot
`summarize_lecture`, `exam_prep`, `explain_formula`, assignment CRUD (`assignments` table). PDF understanding: upload via `/ingest`, the extracted text is passed in as context.

### Research Agent
`summarize_paper`, `extract_formulas`, `uav_research` (web search, synthesize, store a memory note). PDF text comes from `/ingest`.

### Voice
- **Wake word**: offline, no extra engine. In always-listen mode each utterance is transcribed by Whisper; only those starting with the wake phrase (`WAKE = "jarvis"`, configurable) are acted on, the rest ignored.
- **Whisper**: local STT via `/transcribe`.
- **TTS**: Piper via `/speak` (British "Jarvis" voice).
- **Interruptions (barge-in)**: when the mic detects you speaking while Jarvis is talking, playback stops immediately. `echoCancellation`/`noiseSuppression` are requested to cut self-capture.
- **Follow-up memory**: the last few turns (capped ~600 chars) are prepended to each query so "and what about X" resolves.

---

## 2. Benchmarks

**These are estimate ranges, not measured here.** This environment has no GPU and no models. Measure on your machine:

```
docker-compose exec backend python bench.py
```

`bench.py` prints real timings for routing, embeddings, and a chat hop.

### Estimate ranges (Intel Iris Xe, CPU-only Ollama, 16 GB, qwen2.5:3b Q4)

| Operation | Estimate | Notes |
|-----------|----------|-------|
| `intent.classify` | < 1 ms | deterministic, no LLM. 1000 calls in single-digit ms |
| embedding (nomic, short text) | 50-300 ms | small model |
| chat hop (qwen2.5:3b, ~64 tokens) | 3-12 s | CPU only; no iGPU acceleration |
| Whisper STT (base, ~5 s clip) | 5-15 s | use `tiny` to roughly halve it |
| Piper TTS (one sentence) | 0.5-2 s | near realtime |
| moondream vision (one image) | 10-40 s | slowest path on CPU |

### Where the low-resource gains come from

1. **Routing costs zero LLM calls.** The previous design ran one full LLM inference just to classify intent (an extra 3-12 s on this hardware, every request). The deterministic classifier removes that round-trip entirely.
2. **Single-agent dispatch skips synthesis.** A matched request goes straight to one agent with no extra "combine the results" LLM call.
3. **Small models throughout** (3B brain, base Whisper, moondream) sized for 16 GB.
4. **`low_resource` flag** caps optional polish; `max_tool_hops` caps tool rounds; `voice_followup_turns` caps context size.

Net: a routed request that used to need 2 LLM calls (classify + answer) now needs 1. On this hardware that is roughly a 30-60% wall-clock cut on simple routed requests, dominated by the single remaining inference.

---

## 3. Setup

### Prerequisites (once)
```
# Ollama running, with the three models:
ollama pull qwen2.5:3b
ollama pull moondream
ollama pull nomic-embed-text
```
If containers cannot reach Ollama: set Windows env `OLLAMA_HOST=0.0.0.0`, restart Ollama.

### Run
```
cd C:\Users\YOUR_USERNAME\Desktop\jarvis
Remove-Item -Recurse -Force jarvisos
tar -xzf jarvisos.tar.gz -C .
cd jarvisos
docker-compose up -d --build
```
Open `http://localhost:3000`. New tables auto-create on startup.

### Use the new capabilities

**Planner** (HTTP or Telegram):
```
curl.exe -X POST http://localhost:8000/jarvis -H "Content-Type: application/json" -d "{\"message\":\"summarize my exam topic on DFIG wind generators\"}"
```

**University**:
```
curl.exe -X POST http://localhost:8000/university/summarize -H "Content-Type: application/json" -d "{\"text\":\"<lecture text>\"}"
curl.exe -X POST http://localhost:8000/university/exam-prep -H "Content-Type: application/json" -d "{\"topic\":\"control loops\"}"
curl.exe -X POST http://localhost:8000/university/formula -H "Content-Type: application/json" -d "{\"expression\":\"tau = J * alpha\"}"
curl.exe -X POST http://localhost:8000/university/assignments -H "Content-Type: application/json" -d "{\"title\":\"EWG1 report\",\"course\":\"Wind Energy\",\"due_date\":\"2026-06-20\"}"
curl.exe http://localhost:8000/university/assignments
```

**Research**:
```
curl.exe -X POST http://localhost:8000/research/summarize -H "Content-Type: application/json" -d "{\"text\":\"<paper text>\"}"
curl.exe -X POST http://localhost:8000/research/formulas -H "Content-Type: application/json" -d "{\"text\":\"<paper text>\"}"
curl.exe -X POST http://localhost:8000/research/uav -H "Content-Type: application/json" -d "{\"topic\":\"VTOL transition control\"}"
```

**Voice** (HUD, `http://localhost:3000`): mic = push-to-talk; 🜔 = always-listen; ✧ = wake word (say "Jarvis ..."); speaker icon = TTS. Barge-in and follow-up are automatic.

### Tests
```
docker-compose exec backend python -m pytest tests/ -q   # 23 passed
cd jarvisos\pc_agent && python -m pytest tests/ -q        # 9 passed
```

---

## 4. Migration notes

From the single-router build to the multi-agent system.

### Behavior changes
- `/jarvis` and the Telegram brain now call `planner.handle()` instead of `router_agent.route()`. `router_agent.py` remains in the tree but is no longer wired in.
- Intent routing is now deterministic (`agents/intent.py`) instead of an LLM call.

### New, additive
- Agents: `agents/planner.py`, `agents/intent.py`.
- Capabilities: `university/`, `research/` packages and their routers (`/university`, `/research`).
- Table: `assignments` (auto-created on startup, idempotent). `jobs` and `applications` already existed from prior waves.
- Config flags: `low_resource`, `max_tool_hops`, `voice_followup_turns`.
- Tool: `bench.py`.
- Frontend voice toggles: wake word and barge-in are opt-in (off by default); push-to-talk, always-listen, camera, and upload are unchanged. `echoCancellation` is now requested on the mic (an improvement, no action needed).

### Data and dependencies
- No manual DB migration. Tables auto-create and existing rows are untouched.
- No new pip dependencies this wave (`feedparser`, `xhtml2pdf` came with earlier waves).

### To apply
```
docker-compose up -d --build
```
Tables migrate on boot. If you only changed env values, no rebuild is needed.

### Honest limits
- Validated here: compile, cross-module imports, 23 backend + 9 PC-agent tests. The classifier is fully tested.
- Not runtime-tested here (no models, GPU, or browser): live LLM generation, Whisper, Piper, wake word, barge-in, vision. They are wired to documented APIs; the curl commands and the HUD verify them on your machine.
- The Computer agent does not act directly; it points you to the separate PC Agent (its own Telegram bot) for security isolation.
