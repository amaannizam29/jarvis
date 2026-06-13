"""Read/write endpoints consumed by the /dashboard frontend page."""
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from db import get_pool
from config import settings
from memory.store import recent_conversations

router = APIRouter(tags=["dashboard"])


class TaskPatch(BaseModel):
    completed: bool


@router.get("/memories")
async def list_memories(user_id: int = settings.default_user_id):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, content, category, created_at FROM memories WHERE user_id=$1 ORDER BY created_at DESC LIMIT 100",
            user_id,
        )
    return [
        {"id": r["id"], "content": r["content"], "category": r["category"], "created_at": r["created_at"].isoformat()}
        for r in rows
    ]


@router.delete("/memories/{memory_id}")
async def delete_memory(memory_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM memories WHERE id=$1", memory_id)
    return {"deleted": memory_id}


@router.get("/tasks")
async def list_tasks(user_id: int = settings.default_user_id):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, title, due_date, priority, completed FROM tasks WHERE user_id=$1 ORDER BY completed ASC, created_at DESC",
            user_id,
        )
    return [
        {
            "id": r["id"], "title": r["title"],
            "due_date": str(r["due_date"]) if r["due_date"] else None,
            "priority": r["priority"], "completed": r["completed"],
        }
        for r in rows
    ]


@router.patch("/tasks/{task_id}")
async def update_task(task_id: int, patch: TaskPatch):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE tasks SET completed=$1 WHERE id=$2", patch.completed, task_id)
    return {"id": task_id, "completed": patch.completed}


@router.get("/events")
async def list_events(user_id: int = settings.default_user_id, days: int = 7):
    now = datetime.now(timezone.utc)
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, title, start_time, location FROM events
            WHERE user_id=$1 AND start_time BETWEEN $2 AND $3
            ORDER BY start_time ASC
            """,
            user_id, now, now + timedelta(days=days),
        )
    return [
        {"id": r["id"], "title": r["title"], "start_time": r["start_time"].isoformat(), "location": r["location"] or ""}
        for r in rows
    ]


@router.get("/conversations")
async def list_conversations(user_id: int = settings.default_user_id, limit: int = 10):
    return await recent_conversations(user_id, limit)


@router.get("/agent-logs")
async def agent_logs(limit: int = 50):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT timestamp, agent, action, result, duration_ms FROM agent_logs ORDER BY timestamp DESC LIMIT $1",
            limit,
        )
    return [
        {
            "timestamp": r["timestamp"].isoformat(), "agent": r["agent"],
            "action": r["action"], "result": r["result"], "duration_ms": r["duration_ms"],
        }
        for r in rows
    ]
