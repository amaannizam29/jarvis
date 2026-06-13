"""Authority gating for the PC agent.

Destructive or high-impact intents require an explicit "yes" confirmation
before they run. Keeps a per-chat pending action and a short audit log.

Gated intents: file_delete, pc_shutdown, pc_restart, desktop_organize,
file_move, steam_update, steam_install.

Flow:
  user: "delete file notes.txt"
  agent: "This will permanently delete ... Reply 'yes' to confirm or 'no' to cancel."
  user: "yes"  -> action runs
  user: "no"   -> cancelled
Confirmations expire after 60 seconds.
"""
import time

GATED = {
    "file_delete":      "permanently delete files",
    "pc_shutdown":      "shut down your PC",
    "pc_restart":       "restart your PC",
    "desktop_organize": "move files around your Desktop into folders",
    "file_move":        "move files",
    "steam_update":     "start a SteamCMD update (large download)",
    "steam_install":    "install a game via SteamCMD (large download)",
}

_pending: dict[str, dict] = {}     # chat_id -> {intent, arg, ts}
_audit: list[dict] = []            # ring buffer of recent gated actions
_TTL = 60

# Global controls
_paused = {"on": False}            # emergency pause — blocks ALL gated actions
_auto_approve: dict[str, int] = {} # intent -> consecutive yes count; >=3 suggests auto
_AUTO_THRESHOLD = 3
_auto_enabled: set[str] = set()    # intents the user opted to auto-approve


def pause() -> str:
    _paused["on"] = True
    return "PAUSED. All gated actions are blocked until you say 'resume'."


def resume() -> str:
    _paused["on"] = False
    return "Resumed. Gated actions will ask for confirmation again."


def is_paused() -> bool:
    return _paused["on"]


def enable_auto(intent: str) -> str:
    _auto_enabled.add(intent)
    return f"Auto-approve enabled for '{intent}'. It will run without asking. Say 'revoke {intent}' to undo."


def revoke_auto(intent: str) -> str:
    _auto_enabled.discard(intent)
    _auto_approve[intent] = 0
    return f"Auto-approve revoked for '{intent}'."


def is_auto(intent: str) -> bool:
    return intent in _auto_enabled


def needs_confirm(intent: str) -> bool:
    return intent in GATED


def stage(chat_id: str, intent: str, arg: str) -> str:
    _pending[chat_id] = {"intent": intent, "arg": arg, "ts": time.time()}
    what = GATED.get(intent, "perform this action")
    detail = f" ({arg})" if arg else ""
    return f"This will {what}{detail}.\nReply 'yes' to confirm or 'no' to cancel. (expires in {_TTL}s)"


def is_confirmation(text: str) -> str | None:
    t = text.strip().lower()
    if t in ("yes", "y", "confirm", "do it", "go ahead", "proceed", "ok yes"):
        return "yes"
    if t in ("no", "n", "cancel", "stop", "abort", "nevermind", "never mind"):
        return "no"
    return None


def resolve(chat_id: str, decision: str) -> dict | None:
    """Return the staged action if confirmed and not expired, else None."""
    p = _pending.pop(chat_id, None)
    if not p:
        return None
    if time.time() - p["ts"] > _TTL:
        return {"expired": True}
    if decision == "yes":
        _audit.append({"chat_id": chat_id, "intent": p["intent"], "arg": p["arg"], "ts": time.time()})
        if len(_audit) > 100:
            del _audit[0]
        # learn: count consecutive approvals of this intent
        it = p["intent"]
        _auto_approve[it] = _auto_approve.get(it, 0) + 1
        suggest = (_auto_approve[it] >= _AUTO_THRESHOLD and it not in _auto_enabled)
        return {"intent": it, "arg": p["arg"], "suggest_auto": suggest}
    _auto_approve[p["intent"]] = 0
    return {"cancelled": True}


def has_pending(chat_id: str) -> bool:
    p = _pending.get(chat_id)
    if not p:
        return False
    if time.time() - p["ts"] > _TTL:
        _pending.pop(chat_id, None)
        return False
    return True


def audit_log() -> str:
    if not _audit:
        return "No gated actions performed yet."
    lines = ["Recent confirmed actions:"]
    for a in _audit[-10:]:
        ts = time.strftime("%H:%M:%S", time.localtime(a["ts"]))
        lines.append(f"  {ts}  {a['intent']} {a['arg']}")
    return "\n".join(lines)
