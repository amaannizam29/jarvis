"""Sidecar registry — multi-machine awareness (their sidecar model, simplified).

Each PC agent ("sidecar") POSTs a heartbeat with its machine name and
capabilities. The backend tracks which machines are online so the user can
ask "what machines are connected" and (future) target commands per machine.

This is a registry + status layer. The PC agent already executes commands via
its own Telegram bot; this gives the central brain visibility of the fleet.
"""
import time

from fastapi import APIRouter
from pydantic import BaseModel

from log import get_logger

router = APIRouter(prefix="/sidecar", tags=["sidecar"])
logger = get_logger("sidecar")

# machine_name -> {last_seen, caps, chat_id}
_fleet: dict[str, dict] = {}
_STALE = 120  # seconds without heartbeat = offline


class Heartbeat(BaseModel):
    machine: str
    capabilities: list[str] = []
    chat_id: str | None = None


@router.post("/heartbeat")
async def heartbeat(hb: Heartbeat):
    _fleet[hb.machine] = {
        "last_seen": time.time(),
        "caps": hb.capabilities,
        "chat_id": hb.chat_id,
    }
    return {"ok": True, "registered": hb.machine}


@router.get("/list")
async def list_machines():
    now = time.time()
    out = []
    for name, info in _fleet.items():
        online = (now - info["last_seen"]) < _STALE
        out.append({
            "machine": name,
            "online": online,
            "last_seen_s_ago": int(now - info["last_seen"]),
            "capabilities": info["caps"],
        })
    return {"machines": out, "count": len(out),
            "online": sum(1 for m in out if m["online"])}
