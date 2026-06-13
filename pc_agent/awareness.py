"""Continuous screen awareness for the PC agent.

Periodically captures the screen, sends it to the NVIDIA vision model, and if it
detects the user is stuck (error dialogs, the same screen for a long time, a
visible problem) it sends a proactive Telegram nudge.

Off by default. Toggle with Telegram commands:
  "watch my screen"        -> start (default 60s interval)
  "watch my screen 30س"    -> custom interval seconds
  "stop watching"          -> stop
  "what am i doing"        -> one-off analysis right now
"""
import base64
import threading
import time

import requests

_state = {
    "on": False,
    "interval": 60,
    "thread": None,
    "last_summary": "",
    "last_hash": "",
    "same_count": 0,
    "token": "",
    "chat_id": "",
    "nvidia_key": "",
}

# Activity sessions: rolling log of what the user was doing
_sessions: list[dict] = []  # {start, summary}


def _vision(image_path: str, prompt: str, nvidia_key: str) -> str:
    try:
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        resp = requests.post(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {nvidia_key}", "Content-Type": "application/json"},
            json={
                "model": "nvidia/llama-3.2-11b-vision-instruct",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                }],
                "max_tokens": 300, "temperature": 0.3,
            },
            timeout=40,
        )
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        return f"(vision error: {e})"


def _capture() -> str | None:
    import tempfile, os
    path = os.path.join(tempfile.gettempdir(), "jarvis_awareness.png")
    try:
        import mss
        with mss.mss() as sct:
            sct.shot(output=path)
        return path
    except Exception:
        try:
            import pyautogui
            pyautogui.screenshot().save(path)
            return path
        except Exception:
            return None


def _send(token: str, chat_id: str, text: str):
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat_id, "text": text[:4000]}, timeout=20)
    except Exception:
        pass


def analyze_now(nvidia_key: str) -> str:
    """One-off: describe what is on screen right now."""
    path = _capture()
    if not path:
        return "Could not capture the screen."
    return _vision(path,
                   "Briefly describe what the user is doing on this screen in 1-2 sentences. "
                   "Be specific about the app and task.", nvidia_key)


def _loop():
    STUCK_PROMPT = (
        "Look at this screen. Is the user stuck or facing a problem? "
        "Look for: error messages, error dialogs, failed builds, red text, crash reports, "
        "a blocked or confused state. "
        "If there IS a clear problem, reply starting with 'STUCK:' then one sentence on the problem "
        "and one concrete suggestion. "
        "If everything looks normal, reply ONLY with the word 'OK'."
    )
    while _state["on"]:
        path = _capture()
        if path:
            # cheap change detection via file size + first bytes hash
            try:
                with open(path, "rb") as f:
                    head = f.read(4096)
                h = str(len(head)) + str(hash(head))
            except Exception:
                h = ""
            if h and h == _state["last_hash"]:
                _state["same_count"] += 1
            else:
                _state["same_count"] = 0
            _state["last_hash"] = h

            result = _vision(path, STUCK_PROMPT, _state["nvidia_key"])
            # log an activity session entry roughly every 5 checks
            _state["check_n"] = _state.get("check_n", 0) + 1
            if _state["check_n"] % 5 == 1:
                try:
                    summary = _vision(path, "In 8 words or fewer, what app and task is shown?", _state["nvidia_key"])
                    import time as _t
                    _sessions.append({"start": _t.time(), "summary": summary})
                    if len(_sessions) > 50:
                        del _sessions[0]
                except Exception:
                    pass
            if result.upper().startswith("STUCK"):
                msg = result[6:].strip(": ").strip()
                _send(_state["token"], _state["chat_id"], f"I noticed you might be stuck.\n\n{msg}")
                # back off so we don't spam the same problem
                time.sleep(max(_state["interval"] * 3, 120))
                continue

        slept = 0
        while slept < _state["interval"] and _state["on"]:
            time.sleep(1); slept += 1


def start(token: str, chat_id: str, nvidia_key: str, interval: int = 60) -> str:
    if _state["on"]:
        return f"Already watching your screen (every {_state['interval']}s)."
    if not nvidia_key:
        return "Screen watching needs an NVIDIA key in the config (for vision)."
    _state.update({"on": True, "interval": max(15, interval), "token": token,
                   "chat_id": chat_id, "nvidia_key": nvidia_key,
                   "same_count": 0, "last_hash": ""})
    th = threading.Thread(target=_loop, daemon=True)
    _state["thread"] = th
    th.start()
    return f"Now watching your screen every {_state['interval']}s. I'll message you if you look stuck. Say 'stop watching' to stop."


def stop() -> str:
    if not _state["on"]:
        return "Not currently watching your screen."
    _state["on"] = False
    return "Stopped watching your screen."


def recent_activity() -> str:
    """Summarise what the user has been doing from logged sessions."""
    if not _sessions:
        return "No activity logged yet. Start screen watching first."
    import time as _t
    lines = ["Recent activity:"]
    for sess in _sessions[-8:]:
        ago = int((_t.time() - sess["start"]) / 60)
        lines.append(f"  {ago}m ago: {sess['summary']}")
    return "\n".join(lines)


def status() -> str:
    if _state["on"]:
        return f"Screen awareness: ON (every {_state['interval']}s)."
    return "Screen awareness: OFF."
