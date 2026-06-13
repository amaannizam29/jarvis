"""Memory: store/recall facts via local fastembed (offline, 384 dims, no API key needed).
Falls back to no-memory gracefully — chat always works even if embedding fails.
"""
import asyncio
import json

from clients import llm
from config import settings
from db import get_pool
from perf import atimed

EXTRACT_PROMPT = (
    "Extract factual statements about the user from this conversation. "
    "Return ONLY a JSON array of strings. If no new facts, return []. "
    "Only user-specific facts.\n\nConversation:\n"
)

_model = None


def _get_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding("BAAI/bge-small-en-v1.5")
    return _model


def _vec(e: list) -> str:
    return "[" + ",".join(str(x) for x in e) + "]"


def _unfence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


class MemoryManager:

    async def _embed(self, text: str) -> list | None:
        try:
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                None, lambda: list(_get_model().embed([text[:8000]]))[0].tolist()
            )
        except Exception as e:
            print(f"[memory] embed failed: {e}")
            return None

    async def store_memory(self, user_id: int, content: str, category: str) -> int | None:
        e = await self._embed(content)
        if e is None:
            return None
        pool = await get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO memories (user_id, content, category, embedding) "
                "VALUES ($1,$2,$3,$4::vector) RETURNING id",
                user_id, content, category, _vec(e))
        return row["id"]

    async def retrieve_relevant(self, user_id: int, query: str, top_k: int = 5) -> list[str]:
        try:
            return await self._retrieve(user_id, query, top_k)
        except Exception as e:
            print(f"[memory] retrieve failed: {e}")
            return []

    async def _retrieve(self, user_id: int, query: str, top_k: int) -> list[str]:
        e = await self._embed(query)
        if e is None:
            return []
        pool = await get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, content FROM semantic_search($1,$2::vector,$3)",
                user_id, _vec(e), top_k)
            ids = [r["id"] for r in rows]
            if ids:
                await conn.execute("SELECT update_last_accessed($1)", ids)
        return [r["content"] for r in rows]

    async def build_context(self, user_id: int, query: str) -> str:
        mems = await self.retrieve_relevant(user_id, query)
        parts = []
        if mems:
            parts.append("Known facts about the user:\n" + "\n".join(f"- {m}" for m in mems))
        try:
            from memory.knowledge_graph import context_for
            kg = await context_for(user_id, query)
            if kg:
                parts.append(kg)
        except Exception:
            pass
        return "\n\n".join(parts)

    async def extract_and_store(self, user_id: int, conversation: str) -> None:
        try:
            r = await llm.chat.completions.create(
                model=settings.llm_model, max_tokens=512,
                messages=[{"role": "user", "content": EXTRACT_PROMPT + conversation}])
            facts = json.loads(_unfence(r.choices[0].message.content or "[]"))
        except Exception as e:
            print(f"[memory] extract skipped: {e}")
            return
        for f in (facts if isinstance(facts, list) else []):
            if isinstance(f, str) and f.strip():
                try:
                    await self.store_memory(user_id, f.strip(), "extracted")
                except Exception as ex:
                    print(f"[memory] store skipped: {ex}")
        # also build the knowledge graph
        try:
            from memory.knowledge_graph import extract_from
            await extract_from(user_id, conversation)
        except Exception as ex:
            print(f"[kg] extract skipped: {ex}")


memory_manager = MemoryManager()
