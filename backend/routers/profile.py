"""Phase 2 engine + Phase 3 stores.

- /profile/from_cv : extract a structured profile from CV text (Ollama) and save it.
- /profile         : read it back.
- /applications    : add / list job applications ("what have I applied to").
"""
import json

from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel, Field

from extract import extract_text

from clients import llm
from config import settings
from db import get_pool

_bg_tasks: set = set()  # keep refs so background tasks aren't GC'd

router = APIRouter()

PROFILE_PROMPT = (
    "Extract a JSON object from this CV. Keys: name (string), skills (array of "
    "strings), education (array of strings), languages (array of strings), projects "
    "(array of strings), experience (array of strings). Return ONLY the JSON object, "
    "no prose, no code fences.\n\nCV:\n"
)


def _strip(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


class CVText(BaseModel):
    text: str = Field(min_length=30, description="Raw CV text, at least 30 chars")


class Application(BaseModel):
    company: str
    role: str
    status: str = "applied"
    notes: str = ""


async def _extract_and_store(cv_text: str) -> dict:
    cv_text = (cv_text or "").strip()
    if len(cv_text) < 30:
        raise HTTPException(status_code=422, detail="CV text too short (need >= 30 chars).")
    resp = await llm.chat.completions.create(
        model=settings.llm_model, max_tokens=1500,
        messages=[{"role": "user", "content": PROFILE_PROMPT + cv_text[:15000]}])
    try:
        profile = json.loads(_strip(resp.choices[0].message.content or "{}"))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"profile parse failed: {e}")
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO profile (user_id, data) VALUES ($1,$2::jsonb) "
            "ON CONFLICT (user_id) DO UPDATE SET data=EXCLUDED.data, updated_at=NOW()",
            settings.default_user_id, json.dumps(profile))
    return profile


@router.post("/profile/from_cv")
async def profile_from_cv(body: CVText):
    profile = await _extract_and_store(body.text)
    return {"saved": True, "profile": profile}


@router.post("/profile/from_cv_file")
async def profile_from_cv_file(file: UploadFile = File(...)):
    data = await file.read()
    text = extract_text(data, file.filename or "cv")
    profile = await _extract_and_store(text)
    import asyncio
    _t = asyncio.create_task(_trigger_job_search())
    _bg_tasks.add(_t)
    _t.add_done_callback(_bg_tasks.discard)
    return {"saved": True, "source": file.filename, "chars": len(text), "profile": profile}


async def _trigger_job_search():
    """Run a job search in the background after CV is uploaded."""
    try:
        from careeros.engine import run
        summary = await run()
        from config import settings
        if settings.telegram_bot_token and settings.telegram_chat_id:
            import httpx
            from careeros.engine import notification_text
            msg = "CV processed. " + notification_text(summary)
            async with httpx.AsyncClient(timeout=10) as h:
                await h.post(
                    f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                    json={"chat_id": settings.telegram_chat_id, "text": msg})
    except Exception as e:
        print(f"[profile] background job search failed: {e}")


@router.get("/profile")
async def get_profile():
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT data FROM profile WHERE user_id=$1",
                                  settings.default_user_id)
    return {"profile": row["data"] if row else None}


@router.post("/applications")
async def add_application(a: Application):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO applications (user_id, company, role, status, notes) "
            "VALUES ($1,$2,$3,$4,$5) RETURNING id",
            settings.default_user_id, a.company, a.role, a.status, a.notes)
    return {"id": row["id"]}


@router.get("/applications")
async def list_applications():
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, company, role, status, notes, created_at FROM applications "
            "WHERE user_id=$1 ORDER BY created_at DESC", settings.default_user_id)
    return {"applications": [dict(r) | {"created_at": r["created_at"].isoformat()} for r in rows]}