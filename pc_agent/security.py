"""Security primitives for the PC agent. Pure, no I/O side effects beyond realpath."""
import os


def is_authorized(chat_id, whitelist) -> bool:
    """Only whitelisted Telegram chat IDs may issue commands."""
    return str(chat_id) in {str(x) for x in (whitelist or [])}


def is_path_allowed(path: str, roots) -> bool:
    """True only if path resolves inside one of the configured root folders.
    Prevents path traversal (e.g. ../../Windows/System32)."""
    try:
        rp = os.path.realpath(path)
    except Exception:
        return False
    for root in roots or []:
        rr = os.path.realpath(root)
        if rp == rr or rp.startswith(rr + os.sep):
            return True
    return False
