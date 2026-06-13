"""Phase 1: Telegram brain (auto-start, auth, route to agent, /status).

Starts on app startup, long-polls Telegram for your messages, routes them to the
same agent the web UI uses, and replies. Locked to your chat ID. /status runs the
live diagnostics. If no token is set it stays off and the app runs normally.
"""
import asyncio

import httpx

from config import settings
from agents.base_agent import run_agent
from log import get_logger

logger = get_logger("telegram")


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{settings.telegram_bot_token}/{method}"


async def _status_text() -> str:
    from diagnostics import run_all
    results = await run_all()
    lines = ["JarvisOS status:"]
    for r in results:
        lines.append(f"{'OK ' if r['ok'] else 'XX '} {r['name']}: {r['detail']}")
    return "\n".join(lines)


class TelegramBrain:
    def __init__(self) -> None:
        self._task = None
        self._offset = 0
        self._allowed = {str(settings.telegram_chat_id)} if settings.telegram_chat_id else set()

    async def _send(self, client: httpx.AsyncClient, chat_id: str, text: str) -> None:
        try:
            await client.post(_url("sendMessage"), json={"chat_id": chat_id, "text": text[:4000]})
        except Exception as e:
            logger.warning("send failed: %s", e)

    async def _handle(self, client: httpx.AsyncClient, chat_id: str, text: str) -> None:
        cmd = text.strip().lower()
        if cmd in ("/status", "status"):
            logger.info("status requested by %s", chat_id)
            await self._send(client, chat_id, await _status_text())
            return
        if cmd in ("/start", "start"):
            await self._send(client, chat_id, "Jarvis online. Send a message, /status, or 'apply to <company> #<n>'.")
            return
        logger.info("routing message from %s: %s", chat_id, text[:80])
        try:
            reply = await run_agent(text, settings.default_user_id)
        except Exception as e:
            logger.exception("route failed")
            reply = f"Error: {e}"
        await self._send(client, chat_id, reply or "(no response)")

    async def _loop(self) -> None:
        async with httpx.AsyncClient(timeout=70) as client:
            logger.info("brain listening (allowlist: %s)", self._allowed or "OPEN-REFUSE")
            while True:
                try:
                    r = await client.get(_url("getUpdates"),
                                         params={"offset": self._offset, "timeout": 60})
                    for upd in r.json().get("result", []):
                        self._offset = upd["update_id"] + 1
                        msg = upd.get("message") or {}
                        chat_id = str((msg.get("chat") or {}).get("id", ""))
                        text = (msg.get("text") or "").strip()
                        if not text:
                            continue
                        if self._allowed and chat_id not in self._allowed:
                            logger.warning("rejected unauthorized chat %s", chat_id)
                            await self._send(client, chat_id, "Not authorized.")
                            continue
                        await self._handle(client, chat_id, text)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logger.warning("loop error: %s", e)
                    await asyncio.sleep(5)

    def start(self) -> None:
        if not settings.telegram_bot_token:
            logger.info("no token; brain disabled")
            return
        self._task = asyncio.create_task(self._loop())
        logger.info("brain started")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


telegram_brain = TelegramBrain()
