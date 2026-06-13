"""Tools. Web search is keyless (DuckDuckGo) but needs internet; it is guarded
by WEB_SEARCH_ENABLED so it no-ops cleanly when you run offline."""
import asyncio
import httpx
from datetime import datetime, timezone, timedelta

from config import settings
from db import get_pool

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


async def get_calendar_events(date: str, days_ahead: int = 1) -> dict:
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        creds = service_account.Credentials.from_service_account_file(
            settings.google_service_account_file, scopes=SCOPES)
        loop = asyncio.get_event_loop()
        service = await loop.run_in_executor(
            None, lambda: build("calendar", "v3", credentials=creds, cache_discovery=False))
        start = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end = start + timedelta(days=days_ahead)
        result = await loop.run_in_executor(
            None, lambda: service.events().list(
                calendarId=settings.google_calendar_id,
                timeMin=start.isoformat(), timeMax=end.isoformat(),
                singleEvents=True, orderBy="startTime", maxResults=20).execute())
        events = [{
            "title": i.get("summary", "(No title)"),
            "start": i["start"].get("dateTime", i["start"].get("date", "")),
            "end": i["end"].get("dateTime", i["end"].get("date", "")),
            "location": i.get("location", ""),
        } for i in result.get("items", [])]
        return {"events": events}
    except FileNotFoundError:
        return {"error": "Calendar not configured."}
    except Exception as e:
        return {"error": str(e)}


_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


async def search_web(query: str) -> dict:
    """Web search with multiple fallbacks. DuckDuckGo library is unreliable
    (rate-limits often) so we also try the HTML and Lite endpoints directly."""
    if not settings.web_search_enabled:
        return {"error": "Web search is disabled (offline mode)."}

    # Backend 0: Brave Search API (most reliable, needs free key)
    if settings.brave_api_key:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=12) as h:
                resp = await h.get("https://api.search.brave.com/res/v1/web/search",
                                   params={"q": query, "count": 6},
                                   headers={"X-Subscription-Token": settings.brave_api_key,
                                            "Accept": "application/json"})
            data = resp.json()
            hits = [{"title": w.get("title",""), "url": w.get("url",""),
                     "snippet": w.get("description","")} for w in data.get("web", {}).get("results", [])]
            if hits:
                return {"results": hits}
        except Exception:
            pass

    # Backend 1: ddgs library (fast when it works)
    def _ddgs():
        from ddgs import DDGS
        with DDGS() as d:
            return [{"title": h.get("title", ""), "url": h.get("href", ""),
                     "snippet": h.get("body", "")} for h in d.text(query, max_results=6)]
    try:
        r = await asyncio.to_thread(_ddgs)
        if r:
            return {"results": r}
    except Exception:
        pass

    # Backend 2: DuckDuckGo HTML endpoint (scrape)
    try:
        r = await _ddg_html(query)
        if r:
            return {"results": r}
    except Exception:
        pass

    # Backend 3: DuckDuckGo Lite endpoint (scrape)
    try:
        r = await _ddg_lite(query)
        if r:
            return {"results": r}
    except Exception:
        pass

    # Backend 4: Playwright browser (real fingerprint, rarely blocked)
    try:
        from agents.browser_agent import browser_agent
        r = await browser_agent.search(query)
        if r:
            return {"results": r}
    except Exception as e:
        return {"error": f"All search backends failed: {e}"}

    return {"results": [], "note": "No results found for that query."}


async def _ddg_html(query: str) -> list:
    import re, httpx, html as htmlmod
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": _UA}, follow_redirects=True) as h:
        resp = await h.post("https://html.duckduckgo.com/html/", data={"q": query})
    out = []
    # result links + snippets
    links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', resp.text, re.S)
    snippets = re.findall(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', resp.text, re.S)
    def clean(t): return htmlmod.unescape(re.sub(r"<[^>]+>", "", t)).strip()
    for i, (url, title) in enumerate(links[:6]):
        out.append({"title": clean(title), "url": url,
                    "snippet": clean(snippets[i]) if i < len(snippets) else ""})
    return out


async def _ddg_lite(query: str) -> list:
    import re, httpx, html as htmlmod
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": _UA}, follow_redirects=True) as h:
        resp = await h.post("https://lite.duckduckgo.com/lite/", data={"q": query})
    out = []
    links = re.findall(r'<a[^>]*class="result-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', resp.text, re.S)
    def clean(t): return htmlmod.unescape(re.sub(r"<[^>]+>", "", t)).strip()
    for url, title in links[:6]:
        out.append({"title": clean(title), "url": url, "snippet": ""})
    return out


async def create_task(inputs: dict) -> dict:
    title = (inputs.get("title") or "").strip()
    if not title:
        return {"error": "title is required."}
    user_id = inputs.get("user_id", settings.default_user_id)
    priority = inputs.get("priority", "medium")
    due_date = None
    if inputs.get("due_date"):
        try:
            due_date = datetime.strptime(inputs["due_date"], "%Y-%m-%d").date()
        except ValueError:
            return {"error": f"Invalid due_date: {inputs['due_date']}."}
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO tasks (user_id, title, due_date, priority, completed, created_at) "
                "VALUES ($1,$2,$3,$4,FALSE,NOW()) RETURNING id, title, due_date, priority, created_at",
                user_id, title, due_date, priority)
        return {"id": row["id"], "title": row["title"],
                "due_date": str(row["due_date"]) if row["due_date"] else None,
                "priority": row["priority"], "created_at": row["created_at"].isoformat()}
    except Exception as e:
        return {"error": str(e)}


async def get_current_time(timezone_name: str = "") -> dict:
    """Current date and time. Optional IANA tz like 'Europe/Berlin'. Offline-safe."""
    from datetime import datetime
    now = datetime.now().astimezone()
    if timezone_name:
        try:
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo(timezone_name))
        except Exception:
            pass
    return {"iso": now.isoformat(timespec="seconds"),
            "human": now.strftime("%A, %d %B %Y, %H:%M %Z").strip()}


async def get_weather(location: str) -> dict:
    """Current weather via open-meteo (no key). Needs internet; errors cleanly offline."""
    try:
        async with httpx.AsyncClient(timeout=15) as h:
            geo = (await h.get("https://geocoding-api.open-meteo.com/v1/search",
                               params={"name": location, "count": 1})).json()
            results = geo.get("results") or []
            if not results:
                return {"error": f"Unknown location: {location}"}
            loc = results[0]
            fc = (await h.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": loc["latitude"], "longitude": loc["longitude"],
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
            })).json()
        cur = fc.get("current", {})
        return {
            "location": f"{loc['name']}, {loc.get('country', '')}".strip(", "),
            "temperature_c": cur.get("temperature_2m"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "weather_code": cur.get("weather_code"),
        }
    except Exception as e:
        return {"error": f"Weather unavailable (offline?): {e}"}
