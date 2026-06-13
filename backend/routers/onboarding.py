"""First-run onboarding wizard backend."""
from fastapi import APIRouter
from pydantic import BaseModel

from config import settings
from db import get_setting, set_setting, get_pool
from google_oauth import is_connected
from diagnostics import check_telegram

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


class OnboardProfile(BaseModel):
    location: str = ""
    university: str = ""
    interests: str = ""


@router.get("/status")
async def status():
    pool = await get_pool()
    async with pool.acquire() as conn:
        cv = await conn.fetchrow("SELECT user_id FROM profile WHERE user_id=$1", settings.default_user_id)
    tg = await check_telegram()
    google = await is_connected(settings.default_user_id)
    has_profile = bool(await get_setting("location") or await get_setting("university"))
    complete = (await get_setting("setup_complete")) == "true"
    return {
        "google": google,
        "cv": cv is not None,
        "telegram": tg["ok"],
        "telegram_detail": tg["detail"],
        "profile": has_profile,
        "complete": complete,
    }


@router.post("/profile")
async def save_profile(body: OnboardProfile):
    await set_setting("location", body.location)
    await set_setting("university", body.university)
    await set_setting("interests", body.interests)
    return {"saved": True}


@router.post("/complete")
async def complete():
    await set_setting("setup_complete", "true")
    return {"complete": True}
