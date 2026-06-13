"""Google OAuth endpoints. /login -> Google consent; /callback stores tokens."""
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, HTMLResponse

from config import settings
from db import set_setting, get_setting
from google_oauth import make_flow, save_credentials, is_connected, SCOPES
from log import get_logger

router = APIRouter(prefix="/auth/google", tags=["google-auth"])
logger = get_logger("google-auth")

FRONTEND = settings.cors_origins.split(",")[0].strip()


@router.get("/login")
async def login():
    try:
        flow = make_flow()
        auth_url, state = flow.authorization_url(
            access_type="offline", include_granted_scopes="true", prompt="consent")
        await set_setting("oauth_state", state)
        return RedirectResponse(auth_url)
    except FileNotFoundError:
        return HTMLResponse(
            "<h3>Missing client_secret.json</h3><p>Create a Google Cloud OAuth client "
            "and place client_secret.json in the project root, then rebuild.</p>", status_code=500)
    except Exception as e:
        return HTMLResponse(f"<h3>OAuth error</h3><pre>{e}</pre>", status_code=500)


@router.get("/callback")
async def callback(request: Request):
    error = request.query_params.get("error")
    if error:
        return RedirectResponse(f"{FRONTEND}/setup?google=error")
    code = request.query_params.get("code")
    state = await get_setting("oauth_state")
    try:
        flow = make_flow(state=state)
        flow.fetch_token(code=code)
        await save_credentials(settings.default_user_id, flow.credentials)
        logger.info("Google connected")
        return RedirectResponse(f"{FRONTEND}/setup?google=ok")
    except Exception as e:
        logger.exception("callback failed")
        return RedirectResponse(f"{FRONTEND}/setup?google=error&detail={str(e)[:120]}")


@router.get("/status")
async def status():
    return {"connected": await is_connected(settings.default_user_id), "scopes": SCOPES}


@router.delete("/disconnect")
async def disconnect():
    from db import get_pool
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM google_credentials WHERE user_id=$1", settings.default_user_id)
    return {"disconnected": True}
