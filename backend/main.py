"""JarvisOS API — NVIDIA NIM edition (chat, tools, memory, vision, career, university, research)."""
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from config import settings
from clients import llm
from db import get_pool, close_pool
from scheduler import scheduler, setup_scheduler
from agents.browser_agent import browser_agent
from agents.base_agent import run_agent
from memory.store import save_conversation
from telegram_agent import telegram_brain
from db import (ensure_structured_tables, ensure_google_tables, ensure_jobs_table, ensure_applications_columns, ensure_university_tables)
from extract import extract_text
from log import setup_logging, get_logger
import diagnostics

setup_logging()
reqlog = get_logger("http")

SYSTEM_PROMPT = "You are Jarvis, a personal AI assistant. Be concise and direct."


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    await ensure_structured_tables()
    await ensure_applications_columns()
    await ensure_google_tables()
    await ensure_jobs_table()
    from goals import ensure_tables as _ensure_goals
    await _ensure_goals()
    from memory.knowledge_graph import ensure_tables as _ensure_kg
    await _ensure_kg()
    await ensure_university_tables()
    await diagnostics.log_startup()
    setup_scheduler()
    scheduler.start()
    telegram_brain.start()
    get_logger("startup").info("scheduler jobs: %s", [j.id for j in scheduler.get_jobs()])
    yield
    await telegram_brain.stop()
    scheduler.shutdown(wait=False)
    await browser_agent.close()
    await close_pool()
    get_logger("shutdown").info("clean")


app = FastAPI(title="JarvisOS API", lifespan=lifespan)
_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()] or ["*"]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def _timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    dur_ms = (time.perf_counter() - start) * 1000
    reqlog.info("%s %s -> %s  %.0f ms", request.method, request.url.path, response.status_code, dur_ms)
    response.headers["X-Process-Time-ms"] = f"{dur_ms:.0f}"
    return response


class ChatRequest(BaseModel):
    message: str
    history: list = []


class JarvisRequest(BaseModel):
    message: str
    user_id: int = settings.default_user_id


class VisionRequest(BaseModel):
    image: str
    prompt: str = "What do you see? Be concise."


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/diagnostics")
async def diagnostics_endpoint():
    """DB, Redis, Ollama, Telegram, TTS status."""
    checks = await diagnostics.run_all()
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


@app.post("/chat")
async def chat(req: ChatRequest):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + req.history + \
               [{"role": "user", "content": req.message}]
    resp = await llm.chat.completions.create(model=settings.llm_model, max_tokens=2048, messages=messages)
    reply = resp.choices[0].message.content or ""
    return {"response": reply,
            "history": req.history + [{"role": "user", "content": req.message},
                                      {"role": "assistant", "content": reply}]}


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + req.history + \
               [{"role": "user", "content": req.message}]

    async def generate():
        stream = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=2048, messages=messages, stream=True)
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
    return StreamingResponse(generate(), media_type="text/plain")


@app.post("/jarvis")
async def jarvis(req: JarvisRequest):
    response = await run_agent(req.message, req.user_id)
    await save_conversation(req.user_id, [
        {"role": "user", "content": req.message},
        {"role": "assistant", "content": response}])
    return {"response": response}


@app.post("/vision")
async def vision(req: VisionRequest):
    """A camera frame or uploaded image -> local vision model."""
    resp = await llm.chat.completions.create(
        model=settings.vision_model, max_tokens=1024,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": req.prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{req.image}"}},
        ]}])
    return {"response": resp.choices[0].message.content or ""}


@app.post("/ingest")
async def ingest(file: UploadFile = File(...)):
    """Extract content from any uploaded file for Q&A.
    Handles PDF/DOCX/text directly; audio/video/Excel/CSV/zip/JSON via file_processor."""
    import os, tempfile
    data = await file.read()
    name = file.filename or "file"
    ext = os.path.splitext(name)[1].lower()

    ADVANCED = {".mp3",".wav",".m4a",".ogg",".flac",".aac",".opus",
                ".mp4",".mov",".mkv",".avi",".webm",".m4v",
                ".xlsx",".xls",".csv",".tsv",".zip",".json"}

    if ext in ADVANCED:
        tmp = tempfile.mktemp(suffix=ext)
        with open(tmp, "wb") as f:
            f.write(data)
        try:
            from file_processor import process
            result = await process(tmp, name)
            text = result.get("text", "")
            return {"name": name, "chars": len(text), "text": text[:20000], "type": result.get("type")}
        except Exception as e:
            return {"name": name, "chars": 0, "text": "", "error": str(e)}
        finally:
            try: os.remove(tmp)
            except Exception: pass

    try:
        text = extract_text(data, name)
    except Exception as e:
        return {"name": name, "chars": 0, "text": "", "error": str(e)}
    return {"name": name, "chars": len(text), "text": text[:20000]}


from routers import chat as chat_router
from routers import voice as voice_router
from routers import tts as tts_router
from routers import tasks as tasks_router
from routers import dashboard as dashboard_router
from routers import profile as profile_router
from routers import google_auth as google_auth_router
from routers import onboarding as onboarding_router
from routers import briefing as briefing_router
from routers import jobs as jobs_router
from routers import applications as applications_router
from routers import university as university_router
from routers import research as research_router
from routers import dev_agent as dev_agent_router
from routers import voice_live as voice_live_router
from routers import goals as goals_router
from routers import sidecar as sidecar_router

app.include_router(chat_router.router)
app.include_router(voice_router.router)
app.include_router(tts_router.router)
app.include_router(tasks_router.router)
app.include_router(dashboard_router.router)
app.include_router(profile_router.router)
app.include_router(google_auth_router.router)
app.include_router(onboarding_router.router)
app.include_router(briefing_router.router)
app.include_router(jobs_router.router)
app.include_router(applications_router.router)
app.include_router(university_router.router)
app.include_router(research_router.router)
app.include_router(dev_agent_router.router)
app.include_router(voice_live_router.router)
app.include_router(goals_router.router)
app.include_router(sidecar_router.router)
