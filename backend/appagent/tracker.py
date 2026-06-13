"""Application tracking: applied | interview | rejected | offer."""
from config import settings
from db import get_pool

VALID_STATUSES = {"applied", "interview", "rejected", "offer"}


async def create(company: str, role: str, job_id: int | None, cv_text: str,
                 cover_text: str, ats_score: int, ats_missing: list[str]) -> int:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO applications (user_id, company, role, status, job_id, cv_text, "
            "cover_text, ats_score, ats_missing) "
            "VALUES ($1,$2,$3,'applied',$4,$5,$6,$7,$8) RETURNING id",
            settings.default_user_id, company, role, job_id, cv_text, cover_text, ats_score, ats_missing)
    return row["id"]


def _row(r) -> dict:
    d = dict(r)
    if d.get("created_at"):
        d["created_at"] = d["created_at"].isoformat()
    return d


async def list_all() -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, company, role, status, job_id, ats_score, ats_missing, created_at "
            "FROM applications WHERE user_id=$1 ORDER BY created_at DESC", settings.default_user_id)
    return [_row(r) for r in rows]


async def get(app_id: int) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        r = await conn.fetchrow("SELECT * FROM applications WHERE id=$1", app_id)
    return _row(r) if r else None


async def set_status(app_id: int, status: str) -> bool:
    if status not in VALID_STATUSES:
        return False
    pool = await get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute("UPDATE applications SET status=$2 WHERE id=$1", app_id, status)
    return res.endswith("1")
