"""Knowledge graph layer (their 'vault' idea) on top of vector memory.

Stores structured facts as (subject, predicate, object) triples in Postgres.
Extracted automatically after responses, queried by entity, and injected into
context so Jarvis recalls precise relationships, not just fuzzy text matches.

Example triples:
  (Sahil, studies, Mechatronics at THWS)
  (TriFlight, is, UAV project)
  (TriFlight, status, Dean approved)
  (Zainab, relationship, classmate Sahil is interested in)
"""
import json

from clients import chat_with_fallback
from db import get_pool
from log import get_logger

logger = get_logger("kg")

_DDL = """
CREATE TABLE IF NOT EXISTS kg_facts (
    id        SERIAL PRIMARY KEY,
    user_id   INTEGER NOT NULL DEFAULT 1,
    subject   TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object    TEXT NOT NULL,
    confidence DOUBLE PRECISION DEFAULT 0.8,
    updated   TIMESTAMPTZ DEFAULT now(),
    UNIQUE (user_id, subject, predicate)
);
CREATE INDEX IF NOT EXISTS idx_kg_subject ON kg_facts(user_id, lower(subject));
"""

EXTRACT = """\
Extract durable factual triples from this conversation as JSON.
Each triple: {"subject": "...", "predicate": "short relation", "object": "..."}.
Only stable facts about people, projects, preferences, commitments — not small talk.
Max 8 triples. Respond ONLY with a JSON array, no prose.

Conversation:
"""


async def ensure_tables() -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute(_DDL)
    logger.info("kg_facts table ready")


async def upsert_fact(user_id: int, subject: str, predicate: str, obj: str, conf: float = 0.8) -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO kg_facts (user_id, subject, predicate, object, confidence) "
            "VALUES ($1,$2,$3,$4,$5) "
            "ON CONFLICT (user_id, subject, predicate) "
            "DO UPDATE SET object=EXCLUDED.object, confidence=EXCLUDED.confidence, updated=now()",
            user_id, subject.strip()[:200], predicate.strip()[:100], obj.strip()[:400], conf)


async def extract_from(user_id: int, conversation: str) -> int:
    """Pull triples from a conversation and store them. Returns count stored."""
    try:
        resp, _ = await chat_with_fallback(
            max_tokens=512, temperature=0.2,
            messages=[{"role": "user", "content": EXTRACT + conversation[:4000]}])
        raw = (resp.choices[0].message.content or "[]").strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1].lstrip("json").strip()
        triples = json.loads(raw)
    except Exception as e:
        logger.info("kg extract skipped: %s", e)
        return 0
    n = 0
    for t in (triples if isinstance(triples, list) else []):
        if isinstance(t, dict) and t.get("subject") and t.get("predicate") and t.get("object"):
            try:
                await upsert_fact(user_id, t["subject"], t["predicate"], t["object"])
                n += 1
            except Exception as e:
                logger.debug("upsert failed: %s", e)
    if n:
        logger.info("kg stored %d facts", n)
    return n


async def facts_about(user_id: int, entities: list[str], limit: int = 12) -> list[str]:
    """Return readable facts whose subject/object mentions any entity."""
    if not entities:
        return []
    pool = await get_pool()
    clauses, params = [], [user_id]
    for i, e in enumerate(entities, start=2):
        clauses.append(f"(lower(subject) LIKE ${i} OR lower(object) LIKE ${i})")
        params.append(f"%{e.lower()}%")
    where = " OR ".join(clauses)
    async with pool.acquire() as c:
        rows = await c.fetch(
            f"SELECT subject, predicate, object FROM kg_facts "
            f"WHERE user_id=$1 AND ({where}) ORDER BY confidence DESC, updated DESC LIMIT {limit}",
            *params)
    return [f"{r['subject']} {r['predicate']} {r['object']}" for r in rows]


async def all_facts(user_id: int, limit: int = 50) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch(
            "SELECT subject, predicate, object, confidence FROM kg_facts "
            "WHERE user_id=$1 ORDER BY updated DESC LIMIT $2", user_id, limit)
    return [dict(r) for r in rows]


def _entities_from_query(query: str) -> list[str]:
    """Cheap entity guess: capitalized words + known names."""
    import re
    caps = re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", query)
    return list({c for c in caps})[:6]


async def context_for(user_id: int, query: str) -> str:
    ents = _entities_from_query(query)
    facts = await facts_about(user_id, ents)
    if not facts:
        return ""
    return "Relevant facts:\n" + "\n".join(f"- {f}" for f in facts)
