"""Encrypt secrets (Google tokens) at rest with Fernet.

Key source: settings.fernet_key if set, otherwise a key generated once and stored
in app_settings. Setting FERNET_KEY in the environment and keeping it out of the DB
is stronger; the DB fallback exists so the app works with zero setup.
"""
from cryptography.fernet import Fernet

from config import settings
from db import get_setting, set_setting

_cached_key: bytes | None = None


async def _key() -> bytes:
    global _cached_key
    if _cached_key:
        return _cached_key
    if settings.fernet_key:
        _cached_key = settings.fernet_key.encode()
        return _cached_key
    stored = await get_setting("fernet_key")
    if not stored:
        stored = Fernet.generate_key().decode()
        await set_setting("fernet_key", stored)
    _cached_key = stored.encode()
    return _cached_key


async def encrypt(plaintext: str) -> str:
    return Fernet(await _key()).encrypt(plaintext.encode()).decode()


async def decrypt(token: str) -> str:
    return Fernet(await _key()).decrypt(token.encode()).decode()
