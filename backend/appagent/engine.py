"""Application Agent: build a tailored package for a job and track it.

Prepares CV + cover letter + ATS report and records the application. Does NOT
auto-submit to external career portals.
"""
import json

from config import settings
from db import get_pool
from log import get_logger
from careeros import store as jobs_store
from appagent import documents, tracker

logger = get_logger("appagent")


async def _profile() -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT data FROM profile WHERE user_id=$1", settings.default_user_id)
    if not row:
        return {}
    data = row["data"]
    return json.loads(data) if isinstance(data, str) else (data or {})


async def resolve_company_index(company: str, index: int) -> dict | None:
    """'Bosch internship #3' -> the 3rd stored Bosch job, ranked by score."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM jobs WHERE company ILIKE $1 ORDER BY score DESC, created_at DESC",
            f"%{company}%")
    jobs = [dict(r) for r in rows]
    if 1 <= index <= len(jobs):
        return jobs[index - 1]
    return None


async def apply(job: dict) -> dict:
    profile = await _profile()
    if not profile:
        return {"error": "No CV profile on file. Upload your CV first."}

    cv = await documents.generate_cv(profile, job)
    cover = await documents.generate_cover_letter(profile, job)
    ats = documents.ats_report(cv, job)

    app_id = await tracker.create(
        company=job.get("company", ""), role=job.get("title", ""),
        job_id=job.get("id"), cv_text=cv, cover_text=cover,
        ats_score=ats["ats_score"], ats_missing=ats["missing"])

    if job.get("id"):
        try:
            await jobs_store.set_status(job["id"], "applied")
        except Exception:
            pass

    logger.info("application %s created for %s / %s (ATS %s%%)",
                app_id, job.get("company"), job.get("title"), ats["ats_score"])
    return {"application_id": app_id, "company": job.get("company"), "role": job.get("title"),
            "ats_score": ats["ats_score"], "ats_missing": ats["missing"]}


async def apply_by_company(company: str, index: int) -> dict:
    job = await resolve_company_index(company, index)
    if not job:
        return {"error": f"No stored {company} job #{index}. Run a job search first."}
    return await apply(job)
