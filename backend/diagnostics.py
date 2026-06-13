"""Startup diagnostics: DB, Redis, NVIDIA NIM, Telegram, TTS."""
import asyncio
import os

import httpx

from config import settings
from db import get_pool
from log import get_logger

logger = get_logger("diag")


async def check_db() -> dict:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"name": "database", "ok": True, "detail": "connected"}
    except Exception as e:
        return {"name": "database", "ok": False, "detail": str(e)}


async def check_redis() -> dict:
    try:
        import redis.asyncio as redis
        client = redis.from_url(settings.redis_url)
        await client.ping()
        await client.aclose()
        return {"name": "redis", "ok": True, "detail": "ping ok"}
    except Exception as e:
        return {"name": "redis", "ok": False, "detail": str(e)}


async def check_llm() -> dict:
    """Check NVIDIA NIM API by listing models."""
    if not settings.nvidia_api_key:
        return {"name": "nvidia-nim", "ok": False, "detail": "NVIDIA_API_KEY not set"}
    try:
        headers = {"Authorization": f"Bearer {settings.nvidia_api_key}"}
        async with httpx.AsyncClient(timeout=12) as h:
            r = await h.get(f"{settings.nvidia_base_url}/models", headers=headers)
        if r.status_code == 200:
            models = [m.get("id", "") for m in r.json().get("data", [])]
            from clients import provider_names
            chain = " -> ".join(provider_names())
            return {"name": "nvidia-nim", "ok": True,
                    "detail": f"{len(models)} models; fallback chain: {chain}"}
        return {"name": "nvidia-nim", "ok": False, "detail": f"HTTP {r.status_code}: {r.text[:80]}"}
    except Exception as e:
        return {"name": "nvidia-nim", "ok": False, "detail": str(e)}


async def check_telegram() -> dict:
    if not settings.telegram_bot_token:
        return {"name": "telegram", "ok": False, "detail": "no token (disabled)"}
    try:
        async with httpx.AsyncClient(timeout=8) as h:
            r = await h.get(f"https://api.telegram.org/bot{settings.telegram_bot_token}/getMe")
        d = r.json()
        uname = (d.get("result") or {}).get("username", "")
        return {"name": "telegram", "ok": bool(d.get("ok")),
                "detail": f"@{uname}" if uname else "auth failed"}
    except Exception as e:
        return {"name": "telegram", "ok": False, "detail": str(e)}


async def check_tts() -> dict:
    if settings.tts_provider == "edge":
        return {"name": "tts", "ok": True, "detail": "edge-tts (online)"}
    ok = os.path.exists(settings.piper_model_path)
    return {"name": "tts", "ok": ok,
            "detail": "piper voice ready" if ok else f"missing: {settings.piper_model_path}"}


async def run_all() -> list[dict]:
    return list(await asyncio.gather(
        check_db(), check_redis(), check_llm(), check_telegram(), check_tts()))


async def log_startup() -> list[dict]:
    results = await run_all()
    logger.info("---- startup diagnostics ----")
    for r in results:
        logger.info("%-14s %s  %s", r["name"], "OK  " if r["ok"] else "FAIL", r["detail"])
    logger.info("-----------------------------")
    return results
