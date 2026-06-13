"""Google OAuth (Gmail/Calendar/Drive): authorization-code flow + token storage.

Tokens are stored encrypted (cred_crypto) in google_credentials. Requires a
client_secret.json from a Google Cloud OAuth 2.0 Web client, with the redirect URI
settings.google_redirect_uri registered.
"""
import asyncio
import json

import google.auth.transport.requests
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

from config import settings
from cred_crypto import encrypt, decrypt
from db import get_pool
from log import get_logger

logger = get_logger("google")

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/drive.readonly",
]


def make_flow(state: str | None = None) -> Flow:
    return Flow.from_client_secrets_file(
        settings.google_client_secret_file, scopes=SCOPES,
        redirect_uri=settings.google_redirect_uri, state=state)


async def save_credentials(user_id: int, creds: Credentials) -> None:
    enc = await encrypt(creds.to_json())
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO google_credentials (user_id, token_enc, updated_at) "
            "VALUES ($1,$2,NOW()) ON CONFLICT (user_id) DO UPDATE "
            "SET token_enc=EXCLUDED.token_enc, updated_at=NOW()", user_id, enc)
    logger.info("stored Google credentials for user %s", user_id)


async def load_credentials(user_id: int) -> Credentials | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT token_enc FROM google_credentials WHERE user_id=$1", user_id)
    if not row:
        return None
    creds = Credentials.from_authorized_user_info(json.loads(await decrypt(row["token_enc"])), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        await asyncio.to_thread(creds.refresh, google.auth.transport.requests.Request())
        await save_credentials(user_id, creds)
    return creds


async def is_connected(user_id: int) -> bool:
    try:
        return await load_credentials(user_id) is not None
    except Exception as e:
        logger.warning("credential check failed: %s", e)
        return False


def build_service(api: str, version: str, creds: Credentials):
    from googleapiclient.discovery import build
    return build(api, version, credentials=creds, cache_discovery=False)


async def get_service(api: str, version: str, user_id: int | None = None):
    creds = await load_credentials(user_id if user_id is not None else settings.default_user_id)
    if not creds:
        return None
    return await asyncio.to_thread(build_service, api, version, creds)
