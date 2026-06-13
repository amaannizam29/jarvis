"""Career OS run: fetch from sources, score against the saved CV profile, store."""
import json

from config import settings
from db import get_pool
from log import get_logger
from careeros import sources, store
from careeros.scoring import normalize_skills, score_job

logger = get_logger("careeros.engine")


async def _profile_skills() -> set[str]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT data FROM profile WHERE user_id=$1", settings.default_user_id)
    if not row:
        return set()
    data = row["data"]
    if isinstance(data, str):
        data = json.loads(data)
    skills = data.get("skills", []) if isinstance(data, dict) else []
    return normalize_skills(skills)


async def run() -> dict:
    profile = await _profile_skills()
    jobs = await sources.fetch_all()
    logger.info("fetched %d jobs; profile skills: %s", len(jobs), sorted(profile) or "none")

    new_count, best = 0, None
    for j in jobs:
        s = score_job(profile, j.get("title", ""), j.get("description", ""))
        was_new = await store.upsert_job(j, s["score"], s["matched"], s["missing"])
        if was_new:
            new_count += 1
        cand = {**j, **s}
        if best is None or cand["score"] > best["score"]:
            best = cand

    summary = {"fetched": len(jobs), "new": new_count,
               "top": ({"company": best["company"], "title": best["title"], "score": best["score"]}
                       if best else None)}
    logger.info("run summary: %s", summary)
    return summary


def notification_text(summary: dict) -> str:
    new = summary.get("new", 0)
    fetched = summary.get("fetched", 0)
    top = summary.get("top")
    if new > 0:
        lines = [f"Found {new} new internships ({fetched} checked)."]
    else:
        lines = [f"Job scan complete. {fetched} listings checked, all already stored."]
    if top and top.get("company"):
        lines.append(f"Best match: {top['company']} ({top['score']}%).")
    elif top:
        lines.append(f"Best match: {top['title']} ({top['score']}%).")
    return "\n".join(lines)
