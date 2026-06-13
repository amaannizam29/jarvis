"""Briefing endpoints."""
from fastapi import APIRouter

import briefing as briefing_mod
from scheduler import send_telegram

router = APIRouter(tags=["briefing"])


@router.get("/briefing")
async def get_briefing():
    return {"briefing": await briefing_mod.compose(polish=True), "data": await briefing_mod.gather()}


@router.post("/briefing/send")
async def send_briefing():
    text = await briefing_mod.compose(polish=True)
    await send_telegram(text)
    return {"sent": True}
