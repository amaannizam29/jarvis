# JarvisOS - Gemini Edition Setup

## What's different from the Ollama version
- Brain, vision, and embeddings run on Google's servers (Gemini API).
- Your PC runs only Whisper (STT), Piper (TTS), Postgres, Redis — all lightweight.
- Ollama is NOT required. Do not install or run it.
- Responses are 5-10x faster than CPU-only Ollama on your laptop.

## Step 1: Get a free Gemini API key
Go to https://aistudio.google.com/apikey and create a key.
Free tier: 1500 requests/day, enough for personal use.

## Step 2: Set your key in .env
```
cp .env.example .env
```
Open `.env` and set:
```
OLLAMA_API_KEY=your_actual_gemini_key_here
```
Also set your Telegram token/chat ID if you want notifications.

## Step 3: Start
```powershell
docker-compose up -d --build
```
No model pulling needed. Docker builds Whisper + Piper only.

## Step 4: Open
http://localhost:3000

## All agents still work
- Memory, Career, University, Research, Computer, Communication agents: all intact.
- Telegram notifications: intact (set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID).
- Google OAuth (Gmail/Calendar): intact.
- Application Agent (CV/cover PDFs): intact.
- PC Agent (separate desktop service): unchanged, see pc_agent/README.md.

## Notes
- Vision (camera "what is this"): uses gemini-2.0-flash, much faster and more capable than moondream.
- Embeddings: text-embedding-004, 768 dims, same as before — no DB migration needed.
- Data from the Ollama version carries over fully (same Postgres schema).
