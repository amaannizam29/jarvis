"""Background jobs: university monitor, job hunter, memory consolidator, morning briefing."""
import json
from datetime import datetime, timezone

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from clients import llm
from config import settings
from db import get_pool

scheduler = AsyncIOScheduler()


def _strip(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


async def _llm(prompt: str, max_tokens: int = 1024) -> str:
    resp = await llm.chat.completions.create(
        model=settings.llm_model, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content or ""


async def send_telegram(message: str) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        print(f"[Telegram] not configured. Message: {message}")
        return
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=10) as http:
        try:
            await http.post(url, json={"chat_id": settings.telegram_chat_id, "text": message, "parse_mode": "HTML"})
        except Exception as e:
            print(f"[Telegram] send failed: {e}")


async def insert_task(title: str, priority: str = "high") -> int:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO tasks (user_id, title, priority, completed, created_at) VALUES ($1,$2,$3,FALSE,NOW()) RETURNING id",
            settings.default_user_id, title, priority,
        )
    return row["id"]


async def _fetch_recent_emails(hours: int = 2) -> list[dict]:
    # Gmail-backed. Empty if Google is not connected.
    try:
        from tools.google_tools import gmail_unread_important
        return (await gmail_unread_important(10)).get("messages", [])
    except Exception as e:
        print(f"[university_monitor] gmail fetch failed: {e}")
        return []


async def university_monitor() -> None:
    print(f"[{datetime.now()}] university_monitor")
    emails = await _fetch_recent_emails(2)
    if not emails:
        return
    text = "\n\n".join(f"From: {e['from']}\nSubject: {e['subject']}\nBody: {e['snippet']}" for e in emails)
    out = await _llm(
        "Scan these emails. Flag any about exam registration, visa, residence permit, deadlines, scholarship, housing. "
        'Return JSON array: [{"subject":str,"reason":str,"priority":"low"|"medium"|"high"}]. Return [] if nothing. ONLY JSON.\n\n' + text
    )
    try:
        flagged = json.loads(_strip(out))
    except json.JSONDecodeError:
        return
    for item in flagged:
        tid = await insert_task(f"[Email] {item.get('subject','')} — {item.get('reason','')}", item.get("priority", "high"))
        await send_telegram(f"*University Alert*\nSubject: {item.get('subject','')}\nReason: {item.get('reason','')}\nTask #{tid} created.")


async def job_hunter() -> None:
    print(f"[{datetime.now()}] job_hunter (Career OS)")
    from careeros.engine import run, notification_text
    try:
        summary = await run()
        await send_telegram(notification_text(summary))
    except Exception as e:
        print(f"[job_hunter] failed: {e}")


async def memory_consolidator() -> None:
    print(f"[{datetime.now()}] memory_consolidator")
    from memory.store import conversations_since
    from memory.manager import memory_manager
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    msgs = await conversations_since(settings.default_user_id, today)
    if not msgs:
        return
    convo = "\n".join(f"{m.get('role','?').upper()}: {m.get('content','')}" for m in msgs)
    out = await _llm(
        "Extract persistent facts about the user (preferences, goals, relationships, habits, key events). "
        "Return JSON array of strings. [] if nothing. ONLY JSON.\n\n" + convo
    )
    try:
        facts = json.loads(_strip(out))
    except json.JSONDecodeError:
        return
    for fact in facts:
        if fact.strip():
            try:
                await memory_manager.store_memory(settings.default_user_id, fact.strip(), "consolidated")
            except Exception as e:
                print(f"[memory_consolidator] store failed: {e}")


async def morning_briefing() -> None:
    print(f"[{datetime.now()}] morning_briefing")
    from briefing import compose
    try:
        await send_telegram(await compose(polish=True))
    except Exception as e:
        print(f"[morning_briefing] failed: {e}")


async def goal_morning_plan() -> None:
    """Send the morning OKR plan over Telegram."""
    try:
        from goals import morning_plan
        text = await morning_plan(1)
        if text:
            await send_telegram(text)
    except Exception as e:
        log.warning("goal_morning_plan failed: %s", e)


async def goal_evening_review() -> None:
    """Send the evening OKR review over Telegram."""
    try:
        from goals import evening_review
        text = await evening_review(1)
        if text:
            await send_telegram(text)
    except Exception as e:
        log.warning("goal_evening_review failed: %s", e)


def setup_scheduler() -> AsyncIOScheduler:
    scheduler.add_job(university_monitor, IntervalTrigger(hours=1), id="university_monitor", replace_existing=True, misfire_grace_time=300)
    scheduler.add_job(job_hunter, CronTrigger(hour=settings.job_hunter_hour, minute=0), id="job_hunter", replace_existing=True, misfire_grace_time=600)
    scheduler.add_job(memory_consolidator, CronTrigger(hour=0, minute=0), id="memory_consolidator", replace_existing=True, misfire_grace_time=600)
    scheduler.add_job(morning_briefing, CronTrigger(hour=settings.briefing_hour, minute=0), id="morning_briefing", replace_existing=True, misfire_grace_time=1800)
    scheduler.add_job(goal_morning_plan, CronTrigger(hour=settings.briefing_hour, minute=5), id="goal_morning_plan", replace_existing=True, misfire_grace_time=1800)
    scheduler.add_job(goal_evening_review, CronTrigger(hour=20, minute=0), id="goal_evening_review", replace_existing=True, misfire_grace_time=1800)
    return scheduler
