"""Research Agent API."""
from fastapi import APIRouter
from pydantic import BaseModel

from research import tools

router = APIRouter(prefix="/research", tags=["research"])


class TextIn(BaseModel):
    text: str


class TopicIn(BaseModel):
    topic: str


@router.post("/summarize")
async def summarize(body: TextIn):
    return {"summary": await tools.summarize_paper(body.text)}


@router.post("/formulas")
async def formulas(body: TextIn):
    return {"formulas": await tools.extract_formulas(body.text)}


@router.post("/uav")
async def uav(body: TopicIn):
    return {"brief": await tools.uav_research(body.topic)}
