"""Conversation persistence against the `conversations` table (jsonb)."""
import json
from datetime import datetime, timezone

from db import get_pool


async def save_conversation(user_id: int, messages: list[dict]) -> int:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO conversations (user_id, messages) VALUES ($1, $2::jsonb) RETURNING id",
            user_id, json.dumps(messages),
        )
    return row["id"]


async def recent_conversations(user_id: int, limit: int = 10) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, messages, created_at FROM conversations
            WHERE user_id = $1
            ORDER BY created_at DESC
            LIMIT $2
            """,
            user_id, limit,
        )
    return [
        {
            "id": r["id"],
            "messages": json.loads(r["messages"]) if isinstance(r["messages"], str) else r["messages"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def conversations_since(user_id: int, since: datetime) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT messages FROM conversations WHERE user_id = $1 AND created_at >= $2 ORDER BY created_at ASC",
            user_id, since,
        )
    out = []
    for r in rows:
        m = r["messages"]
        out.extend(json.loads(m) if isinstance(m, str) else m)
    return out
