"""Daily executive briefing: weather, calendar, important email, internships,
tasks, deadlines. Degrades gracefully when Google is not connected.
"""
from datetime import datetime, timezone

from clients import llm
from config import settings
from db import get_pool, get_setting
from google_oauth import is_connected
from log import get_logger

logger = get_logger("briefing")

WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Foggy", 48: "Icy fog", 51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 73: "Snow",
    75: "Heavy snow", 80: "Rain showers", 81: "Showers", 82: "Heavy showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm heavy hail",
}


async def _tasks_and_deadlines() -> tuple[list[str], list[str]]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT title, due_date, priority FROM tasks "
            "WHERE user_id=$1 AND completed=FALSE ORDER BY due_date NULLS LAST, created_at",
            settings.default_user_id)
    tasks, deadlines = [], []
    for r in rows:
        tasks.append(f"{r['title']} ({r['priority']})")
        if r["due_date"]:
            deadlines.append(f"{r['title']} due {r['due_date']}")
    return tasks[:10], deadlines[:10]


async def gather() -> dict:
    data: dict = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    # Weather — use stored location or fall back to career_location config
    location = await get_setting("location") or settings.career_location
    if location:
        from tools.implementations import get_weather
        w = await get_weather(location)
        if "error" not in w:
            # Convert numeric WMO code to description
            code = w.get("weather_code")
            w["condition"] = WMO.get(code, f"code {code}")
            data["weather"] = w

    if await is_connected(settings.default_user_id):
        from tools.google_tools import (calendar_list_upcoming, gmail_unread_important,
                                         gmail_detect_internships)
        data["calendar"] = (await calendar_list_upcoming(5)).get("events", [])
        data["important_email"] = (await gmail_unread_important(6)).get("messages", [])
        data["internships"] = (await gmail_detect_internships(8)).get("messages", [])
    else:
        data["google"] = "not connected"

    tasks, deadlines = await _tasks_and_deadlines()
    data["tasks"] = tasks
    data["deadlines"] = deadlines
    return data


def _block(data: dict) -> str:
    lines = []
    w = data.get("weather")
    if w:
        lines.append(
            f"Weather in {w.get('location', '')}: {w.get('condition', '')} "
            f"{w.get('temperature_c')}°C, wind {w.get('wind_kmh')} km/h, "
            f"humidity {w.get('humidity_pct')}%")
    cal = data.get("calendar") or []
    if cal:
        lines.append("Upcoming:")
        lines += [f"  {e['start'][:16]}: {e['summary']}" for e in cal]
    em = data.get("important_email") or []
    if em:
        lines.append("Important email:")
        lines += [f"  {m['subject']} — {m['from']}" for m in em]
    intern = data.get("internships") or []
    if intern:
        lines.append("Internship email:")
        lines += [f"  {m['subject']}" for m in intern]
    if data.get("tasks"):
        lines.append("Tasks:")
        lines += [f"  {t}" for t in data["tasks"]]
    if data.get("deadlines"):
        lines.append("Deadlines:")
        lines += [f"  {d}" for d in data["deadlines"]]
    if data.get("google") == "not connected":
        lines.append("(Google not connected — email and calendar omitted.)")
    return "\n".join(lines) if lines else "Nothing to report."


async def compose(polish: bool = True) -> str:
    data = await gather()
    raw = _block(data)
    if not polish:
        return raw
    try:
        resp = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=600,
            messages=[{"role": "user", "content":
                       "You are Jarvis. Turn this data into a short, crisp morning briefing "
                       "for Sahil. Lead with anything urgent. Keep it under 10 lines.\n\n" + raw}])
        return (resp.choices[0].message.content or raw).strip()
    except Exception as e:
        logger.warning("polish failed, sending raw: %s", e)
        return raw
