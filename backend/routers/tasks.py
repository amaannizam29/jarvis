import httpx
from fastapi import APIRouter
from pydantic import BaseModel

from config import settings

router = APIRouter(prefix="/workflow", tags=["workflow"])


class TaskRequest(BaseModel):
    task: str
    payload: dict = {}


@router.post("/trigger")
async def trigger_task(req: TaskRequest):
    url = f"{settings.n8n_base_url}/webhook/{req.task}"
    async with httpx.AsyncClient(timeout=30) as http:
        resp = await http.post(url, json=req.payload)
    try:
        return resp.json()
    except Exception:
        return {"status": resp.status_code, "body": resp.text}
