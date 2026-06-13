"""Goals / OKR module — objectives, key results, daily actions.

Google-style 0.0-1.0 scoring. Morning planning + evening review run via the
scheduler. Telegram nudges if you fall behind. Backed by Postgres.

Schema (created lazily):
  goals(id, user_id, kind, title, parent_id, target, progress, status, due, created)
    kind: 'objective' | 'key_result' | 'action'
"""
from datetime import date, datetime

from db import get_pool
from log import get_logger

logger = get_logger("goals")

_DDL = """
CREATE TABLE IF NOT EXISTS goals (
    id        SERIAL PRIMARY KEY,
    user_id   INTEGER NOT NULL DEFAULT 1,
    kind      TEXT NOT NULL,                 -- objective | key_result | action
    title     TEXT NOT NULL,
    parent_id INTEGER REFERENCES goals(id) ON DELETE CASCADE,
    target    DOUBLE PRECISION DEFAULT 1.0,
    progress  DOUBLE PRECISION DEFAULT 0.0,  -- 0.0 .. 1.0
    status    TEXT DEFAULT 'active',         -- active | done | dropped
    due       DATE,
    created   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_goals_user ON goals(user_id, kind);
"""


async def ensure_tables() -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute(_DDL)
    logger.info("goals table ready")


async def add_goal(user_id: int, kind: str, title: str,
                   parent_id: int | None = None, due: str | None = None) -> dict:
    pool = await get_pool()
    due_d = None
    if due:
        try: due_d = datetime.fromisoformat(due).date()
        except Exception: due_d = None
    async with pool.acquire() as c:
        row = await c.fetchrow(
            "INSERT INTO goals (user_id, kind, title, parent_id, due) "
            "VALUES ($1,$2,$3,$4,$5) RETURNING id, kind, title, progress, status, due",
            user_id, kind, title, parent_id, due_d)
    return dict(row)


async def update_progress(goal_id: int, progress: float) -> dict:
    progress = max(0.0, min(1.0, progress))
    pool = await get_pool()
    async with pool.acquire() as c:
        status = "done" if progress >= 1.0 else "active"
        row = await c.fetchrow(
            "UPDATE goals SET progress=$1, status=$2 WHERE id=$3 "
            "RETURNING id, kind, title, progress, status", progress, status, goal_id)
        # roll progress up to the parent objective as the mean of its key results
        if row and row["kind"] == "key_result":
            par = await c.fetchrow("SELECT parent_id FROM goals WHERE id=$1", goal_id)
            if par and par["parent_id"]:
                await _recompute_objective(c, par["parent_id"])
    return dict(row) if row else {}


async def _recompute_objective(c, objective_id: int) -> None:
    rows = await c.fetch("SELECT progress FROM goals WHERE parent_id=$1 AND kind='key_result'", objective_id)
    if rows:
        mean = sum(r["progress"] for r in rows) / len(rows)
        st = "done" if mean >= 1.0 else "active"
        await c.execute("UPDATE goals SET progress=$1, status=$2 WHERE id=$3", mean, st, objective_id)


async def list_goals(user_id: int) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch(
            "SELECT id, kind, title, parent_id, progress, status, due "
            "FROM goals WHERE user_id=$1 AND status != 'dropped' "
            "ORDER BY kind DESC, id ASC", user_id)
    return [dict(r) for r in rows]


async def drop_goal(goal_id: int) -> bool:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute("UPDATE goals SET status='dropped' WHERE id=$1 OR parent_id=$1", goal_id)
    return True


async def tree(user_id: int) -> str:
    """Human-readable OKR tree with progress bars."""
    goals = await list_goals(user_id)
    if not goals:
        return "No goals set yet. Add one with the Goals tool or API."
    objs = [g for g in goals if g["kind"] == "objective"]
    krs  = [g for g in goals if g["kind"] == "key_result"]
    acts = [g for g in goals if g["kind"] == "action"]

    def bar(p):
        filled = int(round(p * 10))
        return "█" * filled + "░" * (10 - filled) + f" {int(p*100)}%"

    lines = []
    for o in objs:
        lines.append(f"◆ {o['title']}  [{bar(o['progress'])}]")
        for k in [x for x in krs if x["parent_id"] == o["id"]]:
            lines.append(f"   ├ {k['title']}  [{bar(k['progress'])}]")
            for a in [x for x in acts if x["parent_id"] == k["id"]]:
                mark = "✓" if a["status"] == "done" else "○"
                lines.append(f"   │   {mark} {a['title']}")
    # orphan key results / actions
    for k in [x for x in krs if not any(o["id"] == x["parent_id"] for o in objs)]:
        lines.append(f"○ {k['title']}  [{bar(k['progress'])}]")
    return "\n".join(lines)


async def overall_score(user_id: int) -> float:
    goals = await list_goals(user_id)
    objs = [g for g in goals if g["kind"] == "objective"]
    if not objs:
        return 0.0
    return round(sum(o["progress"] for o in objs) / len(objs), 2)


# ── scheduler hooks ──────────────────────────────────────────────────────────

async def morning_plan(user_id: int = 1) -> str:
    """Compose a morning plan from active objectives and their actions."""
    goals = await list_goals(user_id)
    if not goals:
        return ""
    acts = [g for g in goals if g["kind"] == "action" and g["status"] != "done"]
    score = await overall_score(user_id)
    lines = [f"Morning plan. Overall OKR score: {int(score*100)}%."]
    if acts:
        lines.append("\nToday's actions:")
        for a in acts[:8]:
            lines.append(f"  ○ {a['title']}")
    else:
        lines.append("No open daily actions. Consider adding some under your key results.")
    return "\n".join(lines)


async def evening_review(user_id: int = 1) -> str:
    goals = await list_goals(user_id)
    if not goals:
        return ""
    acts = [g for g in goals if g["kind"] == "action"]
    done = [a for a in acts if a["status"] == "done"]
    open_ = [a for a in acts if a["status"] != "done"]
    score = await overall_score(user_id)
    lines = [f"Evening review. OKR score: {int(score*100)}%.",
             f"Actions done today: {len(done)}/{len(acts)}."]
    if open_:
        lines.append("\nStill open:")
        for a in open_[:8]:
            lines.append(f"  ○ {a['title']}")
        if score < 0.4:
            lines.append("\nYou're behind on your objectives. Tomorrow, pick the two actions that move a key result and do those first.")
    return "\n".join(lines)
