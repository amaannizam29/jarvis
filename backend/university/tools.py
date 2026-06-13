"""University Copilot: lecture summaries, exam prep, formula explanation,
assignment tracking, PDF understanding (text passed in from /ingest)."""
import re

from clients import llm
from config import settings
from db import get_pool
from log import get_logger

logger = get_logger("university")


async def _ask(prompt: str, max_tokens: int = 900) -> str:
    resp = await llm.chat.completions.create(
        model=settings.llm_model, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}])
    return (resp.choices[0].message.content or "").strip()


async def summarize_lecture(text: str) -> str:
    return await _ask(
        "Summarize this lecture material for a student. Give: 3-6 key points, the core "
        "concepts defined briefly, and 2 likely exam questions. Be concise.\n\n" + text[:14000])


async def exam_prep(topic: str, text: str = "") -> str:
    body = f"Topic: {topic}\n\nMaterial:\n{text[:12000]}" if text else f"Topic: {topic}"
    return await _ask(
        "Act as an exam coach. Produce a tight study plan: the must-know concepts, common "
        "pitfalls, and 5 practice questions with short answers.\n\n" + body)


async def explain_formula(expression: str, context: str = "") -> str:
    body = f"Formula/expression: {expression}\nContext: {context[:4000]}"
    return await _ask(
        "Explain this formula in plain language: what each symbol means, what it computes, "
        "the units, and one worked numeric example. Keep it clear and short.\n\n" + body, 700)


# ---- assignment tracking ----
async def add_assignment(title: str, course: str = "", due_date: str | None = None, notes: str = "") -> int:
    pool = await get_pool()
    due = None
    if due_date:
        try:
            from datetime import datetime
            due = datetime.strptime(due_date, "%Y-%m-%d").date()
        except ValueError:
            due = None
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO assignments (user_id, title, course, due_date, notes) "
            "VALUES ($1,$2,$3,$4,$5) RETURNING id",
            settings.default_user_id, title, course, due, notes)
    return row["id"]


async def list_assignments(status: str | None = None) -> list[dict]:
    pool = await get_pool()
    q = "SELECT * FROM assignments WHERE user_id=$1"
    args = [settings.default_user_id]
    if status:
        args.append(status)
        q += " AND status=$2"
    q += " ORDER BY due_date NULLS LAST, created_at"
    async with pool.acquire() as conn:
        rows = await conn.fetch(q, *args)
    out = []
    for r in rows:
        d = dict(r)
        d["due_date"] = str(d["due_date"]) if d["due_date"] else None
        d["created_at"] = d["created_at"].isoformat()
        out.append(d)
    return out


async def set_assignment_status(aid: int, status: str) -> bool:
    pool = await get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute("UPDATE assignments SET status=$2 WHERE id=$1", aid, status)
    return res.endswith("1")


async def handle_university(task: str, ctx: str = "") -> str:
    low = task.lower()
    if any(w in low for w in ("formula", "equation", "derive")):
        return await explain_formula(task, ctx)
    if "exam" in low or "midterm" in low or "study plan" in low:
        return await exam_prep(task, ctx)
    if any(w in low for w in ("assignment", "homework", "deadline", "due")):
        if any(w in low for w in ("list", "show", "what", "pending")):
            items = await list_assignments("open")
            if not items:
                return "No open assignments."
            return "Open assignments:\n" + "\n".join(
                f"- {a['title']} ({a['course'] or 'n/a'})" + (f" due {a['due_date']}" if a['due_date'] else "")
                for a in items)
        title = re.sub(r"(?i).*(assignment|homework)\s*[:\-]?\s*", "", task).strip() or task
        aid = await add_assignment(title)
        return f"Tracked assignment #{aid}: {title}"
    if ctx and ("summar" in low or "lecture" in low or "notes" in low or "pdf" in low):
        return await summarize_lecture(ctx)
    if ctx:
        return await summarize_lecture(ctx)
    return await _ask("You are a university study assistant. Answer concisely.\n\n" + task)
