# JarvisOS: The Complete Manual (Offline Edition)

This guide explains the whole project from absolute zero. You do not need to know
how to code. Read it top to bottom once. After that, jump to the section you need.

This edition runs **offline on your own computer**. The AI brain, the image
(camera) understanding, and the memory all run locally through a program called
Ollama. Nothing is sent to a cloud AI service. Two features (web search and
Telegram messages) are kept but only work when you have internet, because they
physically need it.

The full source code is in the project folder (`jarvisos/`). This manual explains
what every file does, how the parts work together, and exactly how to install and
run it.

---

## Table of Contents

1. What JarvisOS is
2. Words you need to know (read this if you are new)
3. The stack at a glance
4. Will it run on my computer
5. The big picture
6. The folder structure
7. What to install first
8. Installation
9. How to run it
10. The screen, button by button
11. Checking it works
12. File-by-file explanation
13. How each action flows, step by step
14. Background jobs
15. Troubleshooting
16. Making it better or different
17. One-screen quick start

---

## 1. What JarvisOS is

JarvisOS is a personal AI assistant you run on your own machine. It can:

- **Chat by text** using a local AI brain (Ollama).
- **Listen and talk back**: speak to it, it types your words and replies out loud.
- **Always-listen mode**: leave the mic on and just talk, no button.
- **See through your camera live**: point the camera at something and ask, by voice
  or text, "what am I holding," "read this label," "what is this."
- **Read your files**: drop in a PDF, Word doc, or text file and ask questions about it.
- **Look at pictures**: upload an image and ask about it.
- **Remember** facts about you across conversations.
- **Do small jobs**: create tasks, and (when online) search the web.
- **Show a dashboard** of your memories, tasks, and what it has been doing.

It has two halves:
- **Backend**: the hidden engine. Written in Python.
- **Frontend**: the screen you look at (the "HUD"). Written for the web.

Plus a database (stores your data), a cache, and an automation tool. All of these
start automatically. You do not install them by hand.

---

## 2. Words you need to know

Skip this if the terms are familiar.

**Docker**
A program that runs other programs inside sealed boxes called containers. The
benefit: the app works the same on every computer. You install Docker once.

**Container**
One sealed box holding a program and everything it needs. JarvisOS starts five
containers together with a single command.

**Ollama**
A free program that runs AI models directly on your computer, with no internet and
no account. JarvisOS uses Ollama as its brain. You install Ollama and download a
few models into it.

**Model**
The actual AI. You "pull" (download) models into Ollama. We use three: one for
chatting, one for understanding camera images, one for memory.

**Embedding**
A list of numbers that captures the meaning of a piece of text. Similar meanings
make similar numbers. This is how the assistant finds the right memory instead of
matching exact words.

**Vision model**
A model that can look at an image and describe it. Used for the camera and uploaded
pictures.

**Speech to text (STT)**
Turning your spoken words into written text. Done locally by a tool called Whisper.

**Text to speech (TTS)**
Turning text into a spoken voice. Done locally by a tool called Piper (a British
voice, the closest to a "Jarvis" tone).

**Always-listening / VAD**
VAD means "voice activity detection." In always-listen mode, the app watches the
microphone loudness. When you start talking it records, when you go quiet it stops
and sends that chunk to Whisper. That is how it listens without a button.

**Endpoint**
A single "door" on the backend that does one job, like `/chat` or `/vision`.

**localhost**
Your own computer, seen from inside itself. The app runs at addresses like
`http://localhost:3000`.

**Offline vs online**
Offline means no internet. Everything here works offline except web search and
Telegram, which need internet.

---

## 3. The stack at a glance

| Job | Tool | Runs where | Works offline? |
|-----|------|-----------|----------------|
| AI brain (chat, tasks, memory routing) | Ollama model `qwen2.5:3b` | Your computer | Yes |
| Camera / image understanding | Ollama model `moondream` | Your computer | Yes |
| Memory embeddings | Ollama model `nomic-embed-text` | Your computer | Yes |
| Speech to text | faster-whisper | Backend container | Yes |
| Text to speech | Piper (British voice) | Backend container | Yes |
| Read PDFs / Word / text | pypdf, python-docx | Backend container | Yes |
| Database | PostgreSQL + pgvector | Container | Yes |
| Cache | Redis | Container | Yes |
| Automation | n8n | Container | Yes |
| Web search | DuckDuckGo | Backend container | No (needs internet) |
| Telegram alerts | Telegram | Backend container | No (needs internet) |

You do not sign up for any cloud AI key. The only thing you install beyond Docker
is Ollama, and you pull three models into it.

---

## 4. Will it run on my computer

Honest answer: it needs a reasonably capable machine, because the AI runs locally.

- **RAM**: 16GB is the realistic minimum. The models plus the containers share
  memory. On 8GB it will struggle or run out of memory.
- **GPU**: not required. If you have no graphics card (most laptops), the AI runs
  on the processor (CPU). That works, but it is slower.
- **Speed expectation**: a text reply takes a few seconds. The camera answer is the
  slowest, several seconds. This is normal for local AI on a CPU. It is usable, not
  instant.
- **Disk**: a few gigabytes for the models and the container images.

If your machine is weaker, set `WHISPER_MODEL_SIZE=tiny` in the settings file and
keep the small `moondream` vision model. Do not expect snappy performance without a
GPU.

---

## 5. The big picture

```
                              YOU (browser)
                                   |
                +------------------+------------------+
                |                                     |
          HUD chat page (/)                  Dashboard (/dashboard)
          text, mic, always-listen,                  |
          live camera, file upload                   |  refreshes every 30s
                |                                     |
                |  requests (text, audio, images)     v
        +---------------------------------------------------------+
        |                BACKEND (the engine, :8000)              |
        |                                                         |
        |  main.py -> routers/ -> agents/ -> tools/               |
        |     |          |          |          |                  |
        |     |          |          |          +--> create task (database)
        |     |          |          |          +--> web search (online only)
        |     |          |          +--> talks to OLLAMA for chat + vision
        |     |          +--> Whisper (speech in), Piper (voice out), file reading
        |     |                                                   |
        |  config.py (all settings)   db.py (database pool)       |
        +---------------------------+-----------------------------+
                    |               |                  |
                    v               v                  v
              PostgreSQL          Redis        OLLAMA (on your computer)
              (memory, tasks)    (cache)       qwen2.5:3b, moondream,
                                               nomic-embed-text
```

Two ways to think about it:
- **You ask something** -> the screen sends it to the backend -> the backend asks
  Ollama (and maybe runs a tool) -> the answer comes back and is shown and spoken.
- **The camera or a file** -> the backend sends the image to the vision model, or
  extracts the document's text, then answers.

---

## 6. The folder structure

```
jarvisos/
├── .env                      <- your settings (copied from .env.example)
├── .env.example              <- the settings template, commented
├── .gitignore
├── docker-compose.yml        <- starts all 5 containers together
├── README.md                 <- short quick-start
├── DOCUMENTATION.md          <- this file
│
├── backend/                  <- the Python engine
│   ├── Dockerfile            <- recipe to build the backend container
│   ├── requirements.txt      <- list of Python libraries
│   ├── config.py             <- reads ALL settings (one place)
│   ├── clients.py            <- the connection to Ollama
│   ├── db.py                 <- one database connection pool
│   ├── main.py               <- entry point + the main doors (endpoints)
│   ├── agents/
│   │   ├── base_agent.py     <- the assistant with tools (chat box uses this)
│   │   ├── router_agent.py   <- sends a request to the right specialist
│   │   └── browser_agent.py  <- can control a web browser
│   ├── memory/
│   │   ├── schema.sql        <- creates the database tables
│   │   ├── manager.py        <- stores and recalls your facts
│   │   └── store.py          <- saves conversations
│   ├── tools/
│   │   └── implementations.py<- web search, calendar, create-task
│   ├── routers/
│   │   ├── chat.py           <- /agent/chat
│   │   ├── voice.py          <- /transcribe (speech to text)
│   │   ├── tts.py            <- /speak (voice out)
│   │   ├── tasks.py          <- /workflow/trigger
│   │   └── dashboard.py      <- data for the dashboard
│   └── scheduler.py          <- timed background jobs
│
├── frontend/                 <- the screen (HUD)
│   ├── Dockerfile
│   ├── package.json + configs
│   └── app/
│       ├── page.tsx          <- the HUD chat page
│       └── dashboard/page.tsx<- the dashboard page
│
└── n8n/
    └── event_registration.json  <- an example automation
```

---

## 7. What to install first

You install exactly two programs. Everything else comes inside the containers.

**A. Docker Desktop**
Download from https://www.docker.com/products/docker-desktop and install it. Open
it once so the Docker engine is running in the background.

**B. Ollama (the local brain) plus three models**
Download from https://ollama.com and install it. It runs quietly in the background.
Then open a terminal (PowerShell on Windows) and pull the three models:

```
ollama pull qwen2.5:3b
ollama pull moondream
ollama pull nomic-embed-text
```

Each download is a few hundred megabytes to a couple of gigabytes. Do this once.

Check Ollama is running: open `http://localhost:11434` in a browser. It should say
"Ollama is running."

You also need the project folder. If you have the tar file:

```
tar -xzf jarvisos.tar.gz
cd jarvisos
```

---

## 8. Installation

### Step 1: Create your settings file

```
cp .env.example .env
```

Open `.env` in a text editor. For a fully local setup you do not have to change
anything. The defaults already point at Ollama and the local voices.

Optional edits:
- To get phone alerts from the background jobs, fill `TELEGRAM_BOT_TOKEN` and
  `TELEGRAM_CHAT_ID` (needs internet).
- To force web search off when offline, set `WEB_SEARCH_ENABLED=false`.
- If your machine is slow, set `WHISPER_MODEL_SIZE=tiny`.

Why one file: every setting is read from here, through `backend/config.py`. Nothing
is hard-coded elsewhere.

### Step 2: Build and start

```
docker-compose up -d --build
```

The first build takes several minutes. It downloads the container images, installs
the libraries, downloads the web browser the assistant can drive, and downloads the
British voice for Piper. Later starts are fast.

Watch progress or errors:

```
docker-compose logs -f backend
```

Stop everything: `docker-compose down`
Stop and erase stored data: `docker-compose down -v`

The first time you use voice, Whisper downloads its model once. After that it is
offline.

---

## 9. How to run it

After the build:

- HUD chat: open `http://localhost:3000`
- Dashboard: open `http://localhost:3000/dashboard`
- Backend health check: open `http://localhost:8000/health` (should say ok)

Make sure Ollama is running first, every time. If Ollama is off, the chat cannot
think.

---

## 10. The screen, button by button

The chat page is the "HUD." At the bottom is a row of controls. From left to right:

1. **Upload button (a plus sign).** Pick a file.
   - An image goes to the vision model. Type a question first to guide it.
   - A PDF, Word, or text file gets its text pulled out and attached. A small DOC tag
     appears. Your next questions are answered using that document until you clear
     the tag.
2. **Microphone button (push to talk).** Press it, speak, press again. Your words are
   transcribed and sent. The reply is spoken back.
3. **Always-listen button.** Toggle it on and just talk. When you pause, it sends
   what you said. It mutes itself while it is thinking or speaking so it does not
   hear its own voice. Toggle it off to stop.
4. **Camera button (live).** Turns the webcam on. A small live video docks in the
   corner and stays on. Now any question, typed or spoken, is answered about whatever
   the camera sees at that moment. Press again to turn the camera off.
5. **Text field.** Type a message and press Enter or SEND.
6. **Speaker button.** Toggles whether replies are read aloud.
7. **SEND button.** Sends the typed message.

The glowing core at the top pulses while it is thinking and turns green when a live
mode (camera or always-listen) is active.

Important: the chat box talks to the assistant with memory and tools, so when you
say "add a task to call mum tomorrow," it creates a real task that shows on the
dashboard, and facts you tell it are remembered.

---

## 11. Checking it works

From a terminal:

```
curl http://localhost:8000/health
```

Should return ok. Then in the HUD:
- Type "hello" and send. You get a reply (and hear it if the speaker is on).
- Type "remember that my favorite color is teal," then later ask "what is my
  favorite color." It should recall it.
- Open the camera, hold something up, say or type "what am I holding."
- Upload a PDF, then ask "summarize this."

Then open the dashboard. You should see memories and any tasks you created.

---

## 12. File-by-file explanation

### Root

**`.env`** holds your settings. The only file you might edit.
**`.env.example`** is the commented template you copy to `.env`.
**`.gitignore`** stops secrets from being uploaded if you use git.
**`docker-compose.yml`** defines the five containers (database, cache, backend,
frontend, n8n), how they connect, and that the database loads its tables on first
start. Your settings flow into the backend container from `.env`.

### Backend core

**`config.py`** is the single place all settings are read. It knows where Ollama is
(`http://host.docker.internal:11434/v1`, the address of your computer from inside
the container), which models to use, the voice, and so on. Everything else reads
`from config import settings`.

**`clients.py`** opens one connection to Ollama and shares it. The same connection
is used for chatting, for the camera vision model, and for embeddings.

**`db.py`** keeps a small pool of database connections open and reuses them, which
is much faster than opening a new one each time. It also writes a log row each time
a specialist agent runs, which feeds the dashboard's activity panel.

**`main.py`** is the entry point. It starts the database pool and the background jobs
when the app boots, and it defines the main doors:
- `/health`: am I alive.
- `/chat`: plain chat with the brain.
- `/chat/stream`: the same, streamed word by word.
- `/jarvis`: the full multi-specialist route.
- `/vision`: send a camera frame or image to the vision model.
- `/ingest`: pull the text out of an uploaded PDF, Word, or text file.

### Backend agents

**`base_agent.py`** is the assistant the chat box uses. It first recalls your
relevant memories and adds them to the prompt, then asks the brain. If the brain
decides to use a tool (like creating a task), the backend runs that tool, hands the
result back, and the brain finishes its answer.

**`router_agent.py`** can split a request across specialists (email, calendar,
research, task, memory, general) and combine their answers. Each specialist run is
timed and logged.

**`browser_agent.py`** can drive a real web browser by turning your instruction into
a list of clicks and types. Used only when asked.

### Backend memory

**`schema.sql`** builds the database: people, memories (with their meaning numbers),
conversations, tasks, events, and an activity log. It also creates the function that
finds the most similar memories, and adds one starter user.

**`manager.py`** stores and recalls facts using meaning. It turns text into numbers
with the local embedding model, saves them, and later finds the closest matches to
your question. It also asks the brain to pull durable facts out of a conversation
and saves them.

**`store.py`** saves and loads conversation history.

### Backend tools

**`implementations.py`** holds the real actions: web search (DuckDuckGo, switched off
cleanly when offline), reading the calendar (optional), and creating a task in the
database.

### Backend routers

- **`chat.py`** -> `/agent/chat`: runs the assistant with memory and tools, saves the
  conversation, and pulls out new facts in the background. The HUD chat box uses this.
- **`voice.py`** -> `/transcribe`: takes your recorded audio and runs Whisper locally
  to get text. The model loads once on first use.
- **`tts.py`** -> `/speak`: turns text into a spoken voice. By default Piper (offline,
  British). Set the provider to "edge" for an online Microsoft voice instead.
- **`tasks.py`** -> `/workflow/trigger`: starts an n8n automation.
- **`dashboard.py`**: the data the dashboard reads (memories, tasks, events,
  conversations, activity), plus ticking a task done and deleting a memory.

**`scheduler.py`** runs the timed jobs described in section 14.

**`Dockerfile`** builds the backend: install the libraries, the browser, and the
British voice file, then run the server.

### Frontend

**`app/page.tsx`** is the HUD: text chat, push-to-talk, always-listen, live camera,
file upload, and speak-back, all wired to the backend. The chat box points at the
assistant endpoint so memory and tasks persist.

**`app/dashboard/page.tsx`** shows five panels and refreshes every 30 seconds.

---

## 13. How each action flows, step by step

**Type a message**
You type, press send. The screen calls `/agent/chat`. The backend recalls your
memories, asks the brain (Ollama), runs any tool the brain requests, and returns the
reply. The screen shows it and speaks it.

**Push to talk**
Press the mic, speak, press again. The recording goes to `/transcribe`. Whisper
returns text. That text is then sent exactly like a typed message.

**Always-listen**
With the toggle on, the page watches mic loudness. When you speak then pause, it
captures that chunk and sends it to `/transcribe`, then treats the text as your
question. It ignores sound while it is thinking or speaking.

**Live camera**
Press the camera button. The webcam stays on. When you ask anything (typed or
spoken) while it is on, the page grabs the current frame and sends it with your
question to `/vision`. The vision model answers about that exact moment.

**Upload an image**
Pick an image with the plus button. The page sends it to `/vision` with your typed
question (or a default "describe this image").

**Upload a document**
Pick a PDF, Word, or text file. The page sends it to `/ingest`, which pulls out the
text. That text is attached to your following questions until you clear the DOC tag,
so you can ask things like "summarize this" or "what does section 3 say."

**The dashboard**
It asks the backend every 30 seconds for your memories, tasks, events,
conversations, and the activity log, and shows them. You can tick tasks done and
delete memories there.

---

## 14. Background jobs

`scheduler.py` runs three jobs on a timer, started automatically:

- **University monitor (hourly)**: scans recent emails (you wire in your email),
  flags anything urgent, creates a task, and messages you on Telegram.
- **Job hunter (daily, 8am)**: searches for relevant roles and sends a ranked list
  on Telegram.
- **Memory consolidator (midnight)**: reads the day's conversations and saves the
  durable facts.

The Telegram messages need internet and the Telegram settings filled in. Without
them, the jobs simply print to the log. Web search inside the job needs internet too.

---

## 15. Troubleshooting

**Chat says it cannot connect, or replies error**
Ollama is probably not running, or the container cannot reach it. First confirm
`http://localhost:11434` says "Ollama is running." If it does but the backend still
cannot reach it, set a system environment variable `OLLAMA_HOST=0.0.0.0`, restart
Ollama, then `docker-compose up -d --build` again.

**The model name is not found**
You did not pull it. Run `ollama pull qwen2.5:3b` (and `moondream`,
`nomic-embed-text`). Names in `.env` must match what you pulled.

**Everything is slow**
Expected on a CPU. Use a smaller Whisper model (`WHISPER_MODEL_SIZE=tiny`), keep the
small vision model, and close other heavy apps. 16GB RAM is the practical minimum.

**The voice does not play**
If Piper errors in `docker-compose logs backend`, set `TTS_PROVIDER=edge` in `.env`
(this voice needs internet) and rebuild while you investigate. Also check the
speaker button is on.

**Microphone or camera does nothing**
The browser must have permission and a secure page. `localhost` counts as secure.
Allow the mic and camera when the browser asks.

**Always-listen triggers on noise or cuts me off**
It is loudness-based and crude. In `app/page.tsx` raise the `THRESH` number to ignore
more background noise, or increase `SILENCE_MS` so it waits longer before stopping.
Push-to-talk is the reliable mode.

**Vector or "dimension" error from the database**
The embedding size must match the database column. Both are 768 by default
(`nomic-embed-text`). If you change the embedding model, change `EMBEDDING_DIM` and
the `vector(768)` size in `schema.sql` to match, then recreate the table.

**The frontend loads but every request fails**
Confirm the backend at `http://localhost:8000/health`. If you changed the frontend
port, update `CORS_ORIGINS` in `.env` and rebuild.

**Changes to `.env` are ignored**
Restart: `docker-compose up -d` again so the container re-reads them.

**Web search or Telegram does nothing**
Both need internet. Offline, they are expected to do nothing.

---

## 16. Making it better or different

**Sharper camera answers**
`moondream` is small and fast but basic. For more detail, set
`VISION_MODEL=llava:7b` in `.env` and run `ollama pull llava:7b`. Slower, smarter.

**A smarter brain (if your machine allows)**
Set `LLM_MODEL=qwen2.5:7b` in `.env` and `ollama pull qwen2.5:7b`. Better at tasks
and tools, noticeably slower on a CPU.

**A different voice**
Piper has many voices. Change `PIPER_MODEL_PATH` to another downloaded voice file,
or set `TTS_PROVIDER=edge` and pick an `TTS_VOICE` for the online voice.

**Turn off internet features for a pure-offline run**
Set `WEB_SEARCH_ENABLED=false` and leave the Telegram settings blank.

**Add a tool, a specialist, a job, or an automation**
- Tool: add a function in `implementations.py`, list it in `TOOLS` in
  `base_agent.py`, add a branch in `execute_tool`.
- Specialist: add a class with a `run` method in `router_agent.py`, register it, and
  mention it in the router prompt.
- Job: add a function in `scheduler.py` and register it in `setup_scheduler`.
- Automation: build it in n8n, export to the `n8n/` folder, trigger it from the app.

---

## 17. One-screen quick start

```
# 1. Install Docker Desktop and Ollama, then pull the models:
ollama pull qwen2.5:3b
ollama pull moondream
ollama pull nomic-embed-text

# 2. From the project folder:
cp .env.example .env
docker-compose up -d --build

# 3. Open the app:
#    http://localhost:3000            (chat, voice, camera, files)
#    http://localhost:3000/dashboard  (memories, tasks, activity)
```

That is the whole system, running offline on your machine. Re-read any section
whenever you touch that part.
