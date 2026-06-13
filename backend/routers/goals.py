"""Goals / OKR API endpoints."""
from fastapi import APIRouter
from pydantic import BaseModel, Field

import goals as goals_mod

router = APIRouter(prefix="/goals", tags=["goals"])


class GoalIn(BaseModel):
    kind: str = Field(..., description="objective | key_result | action")
    title: str
    parent_id: int | None = None
    due: str | None = None
    user_id: int = 1


class ProgressIn(BaseModel):
    progress: float


@router.get("")
async def list_all(user_id: int = 1):
    return {"goals": await goals_mod.list_goals(user_id),
            "score": await goals_mod.overall_score(user_id)}


@router.get("/tree")
async def tree(user_id: int = 1):
    return {"tree": await goals_mod.tree(user_id),
            "score": await goals_mod.overall_score(user_id)}


@router.post("")
async def add(body: GoalIn):
    if body.kind not in ("objective", "key_result", "action"):
        return {"error": "kind must be objective, key_result, or action"}
    return await goals_mod.add_goal(body.user_id, body.kind, body.title, body.parent_id, body.due)


@router.patch("/{goal_id}/progress")
async def progress(goal_id: int, body: ProgressIn):
    return await goals_mod.update_progress(goal_id, body.progress)


@router.delete("/{goal_id}")
async def drop(goal_id: int):
    await goals_mod.drop_goal(goal_id)
    return {"dropped": goal_id}
