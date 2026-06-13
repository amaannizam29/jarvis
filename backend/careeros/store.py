"""PostgreSQL storage for Career OS jobs."""
from config import settings
from db import get_pool


async def upsert_job(job: dict, score: int, matched: list[str], missing: list[str]) -> bool:
    """Insert if new. Returns True if it was newly inserted (for 'N new' counting)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO jobs (source, external_id, company, title, location, url, description, "
            "posted_at, score, matched_skills, missing_skills, status) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,'new') "
            "ON CONFLICT (source, external_id) DO UPDATE "
            "SET score=EXCLUDED.score, matched_skills=EXCLUDED.matched_skills, "
            "missing_skills=EXCLUDED.missing_skills "
            "RETURNING (xmax = 0) AS inserted",
            job["source"], job.get("external_id", ""), job.get("company", ""),
            job.get("title", ""), job.get("location", ""), job.get("url", ""),
            job.get("description", ""), job.get("posted_at", ""),
            score, matched, missing)
    return bool(row and row["inserted"])


def _row(r) -> dict:
    d = dict(r)
    if d.get("created_at"):
        d["created_at"] = d["created_at"].isoformat()
    return d


async def list_jobs(status: str | None = None, min_score: int = 0, limit: int = 50) -> list[dict]:
    pool = await get_pool()
    clauses = ["score >= $1"]
    args = [min_score]
    if status:
        args.append(status)
        clauses.append(f"status = ${len(args)}")
    where = " AND ".join(clauses)
    args.append(limit)
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT * FROM jobs WHERE {where} ORDER BY score DESC, created_at DESC LIMIT ${len(args)}", *args)
    return [_row(r) for r in rows]


async def get_job(job_id: int) -> dict | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        r = await conn.fetchrow("SELECT * FROM jobs WHERE id=$1", job_id)
    return _row(r) if r else None


async def set_status(job_id: int, status: str) -> bool:
    pool = await get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute("UPDATE jobs SET status=$2 WHERE id=$1", job_id, status)
    return res.endswith("1")


async def delete_job(job_id: int) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM jobs WHERE id=$1", job_id)


async def stats() -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn:
        counts = await conn.fetch("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")
        top = await conn.fetchrow("SELECT company, title, score FROM jobs ORDER BY score DESC LIMIT 1")
    return {"by_status": {r["status"]: r["n"] for r in counts},
            "top": (dict(top) if top else None)}
