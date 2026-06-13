"""Career OS API: search, list, detail (+ skill-gap), save/dismiss, stats."""
from fastapi import APIRouter
from pydantic import BaseModel

from clients import llm
from config import settings
from careeros import engine, store

router = APIRouter(prefix="/jobs", tags=["jobs"])


class StatusUpdate(BaseModel):
    status: str  # saved | dismissed | applied | new


@router.post("/search")
async def search_now(refresh: bool = False):
    """Run a Career OS cycle. Pass ?refresh=true to clear stored jobs and re-fetch all."""
    if refresh:
        from db import get_pool
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM jobs")
    return await engine.run()


@router.get("")
async def list_jobs(status: str | None = None, min_score: int = 0, limit: int = 50):
    return {"jobs": await store.list_jobs(status=status, min_score=min_score, limit=limit)}


@router.get("/stats")
async def job_stats():
    return await store.stats()


@router.get("/{job_id:int}")
async def job_detail(job_id: int, analyze: bool = False):
    job = await store.get_job(job_id)
    if not job:
        return {"error": "not found"}
    if analyze:
        job["analysis"] = await _skill_gap(job)
    return job


@router.patch("/{job_id:int}")
async def update_status(job_id: int, body: StatusUpdate):
    ok = await store.set_status(job_id, body.status)
    return {"updated": ok, "status": body.status}


@router.delete("/{job_id:int}")
async def remove(job_id: int):
    await store.delete_job(job_id)
    return {"deleted": True}


async def _skill_gap(job: dict) -> str:
    missing = ", ".join(job.get("missing_skills") or []) or "none detected"
    matched = ", ".join(job.get("matched_skills") or []) or "none detected"
    prompt = (f"Job: {job.get('title')} at {job.get('company')}.\n"
              f"Skills I already have that match: {matched}.\n"
              f"Skills in the posting I lack: {missing}.\n"
              "In 3 short bullets: how strong is my fit, what to learn first, and one line "
              "to emphasize in my application. Be concrete and brief.")
    try:
        resp = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=400,
            messages=[{"role": "user", "content": prompt}])
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        return f"(analysis unavailable: {e})"
