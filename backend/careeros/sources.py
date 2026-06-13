"""Job sources. Arbeitsagentur official API + RSS. No LinkedIn, no scraping.
Filters out Ausbildung/apprenticeship/irrelevant jobs post-fetch.
"""
import asyncio
import httpx
from config import settings
from log import get_logger
from careeros.scoring import is_irrelevant

logger = get_logger("careeros.sources")

AA_URL     = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobs"
AA_HEADERS = {"X-API-Key": "jobboerse-jobsuche"}
AA_DETAIL  = "https://www.arbeitsagentur.de/jobsuche/jobdetail/"


class ArbeitsagenturSource:
    name = "arbeitsagentur"

    async def fetch(self, what: str, where: str = "", employer: str = "", limit: int = 25) -> list[dict]:
        params: dict = {"size": limit, "page": 1}
        if what:    params["was"] = what
        if where:   params["wo"] = where; params["umkreis"] = 50
        if employer: params["arbeitgeber"] = employer
        try:
            async with httpx.AsyncClient(timeout=20, headers=AA_HEADERS) as h:
                r = await h.get(AA_URL, params=params)
            data = r.json()
        except Exception as e:
            logger.warning("arbeitsagentur fetch failed (%s): %s", employer or what, e)
            return []

        out = []
        for j in (data.get("stellenangebote") or []):
            ref = j.get("refnr", "")
            title = j.get("titel", "") or j.get("beruf", "") or ""
            if is_irrelevant(title):
                continue          # drop Ausbildung/Kfz/irrelevant
            out.append({
                "source": self.name,
                "external_id": ref,
                "company": j.get("arbeitgeber", "") or "",
                "title": title,
                "location": (j.get("arbeitsort") or {}).get("ort", ""),
                "url": j.get("externeUrl") or (AA_DETAIL + ref if ref else ""),
                "description": title,
                "posted_at": j.get("aktuelleVeroeffentlichungsdatum", "") or "",
            })
        return out


class RSSSource:
    name = "rss"

    def __init__(self, feeds: list[str]):
        self.feeds = [f.strip() for f in feeds if f.strip()]

    async def fetch(self, limit: int = 25) -> list[dict]:
        if not self.feeds:
            return []
        def parse_all():
            import feedparser
            items = []
            for url in self.feeds:
                feed = feedparser.parse(url)
                for e in feed.entries[:limit]:
                    title = getattr(e, "title", "")
                    if is_irrelevant(title):
                        continue
                    items.append({
                        "source": self.name,
                        "external_id": getattr(e, "id", getattr(e, "link", "")),
                        "company": getattr(e, "author", getattr(feed.feed, "title", "rss")),
                        "title": title,
                        "location": "",
                        "url": getattr(e, "link", ""),
                        "description": getattr(e, "summary", ""),
                        "posted_at": getattr(e, "published", ""),
                    })
            return items
        try:
            return await asyncio.to_thread(parse_all)
        except Exception as e:
            logger.warning("rss fetch failed: %s", e)
            return []


def target_companies() -> list[str]:
    return [c.strip() for c in settings.target_companies.split(",") if c.strip()]


def general_queries() -> list[str]:
    return [q.strip() for q in settings.career_queries.split(";") if q.strip()]


async def fetch_all(limit_per: int = 15) -> list[dict]:
    aa  = ArbeitsagenturSource()
    rss = RSSSource(settings.job_rss_feeds.split(","))
    where = settings.career_location

    tasks = []
    # General keyword queries (Praktikum / Werkstudent variants)
    for q in general_queries()[:30]:   # cap to avoid rate limits
        tasks.append(aa.fetch(what=q, where=where, limit=limit_per))
    # Per-company targeted search
    for company in target_companies()[:40]:
        tasks.append(aa.fetch(what="Praktikum Werkstudent internship", employer=company, limit=5))
    tasks.append(rss.fetch(limit=limit_per))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    jobs: list[dict] = []
    for res in results:
        if isinstance(res, list):
            jobs.extend(res)

    # De-dupe within this batch
    seen, unique = set(), []
    for j in jobs:
        key = (j["source"], j.get("external_id", ""))
        if key not in seen and j.get("external_id"):
            seen.add(key)
            unique.append(j)
    return unique
