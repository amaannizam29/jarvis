"""Application Agent API: apply, track, status, download tailored CV/cover PDFs."""
from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from appagent import engine, tracker, documents

router = APIRouter(prefix="/applications", tags=["applications"])


class ApplyRequest(BaseModel):
    job_id: int | None = None
    company: str | None = None
    index: int = 1


class StatusUpdate(BaseModel):
    status: str  # applied | interview | rejected | offer


@router.post("/apply")
async def apply(body: ApplyRequest):
    if body.job_id is not None:
        from careeros.store import get_job
        job = await get_job(body.job_id)
        if not job:
            return {"error": "job not found"}
        return await engine.apply(job)
    if body.company:
        return await engine.apply_by_company(body.company, body.index)
    return {"error": "provide job_id or company"}


@router.get("")
async def list_applications():
    return {"applications": await tracker.list_all()}


@router.get("/{app_id:int}")
async def get_application(app_id: int):
    app = await tracker.get(app_id)
    return app or {"error": "not found"}


@router.patch("/{app_id:int}")
async def update_status(app_id: int, body: StatusUpdate):
    ok = await tracker.set_status(app_id, body.status)
    return {"updated": ok, "status": body.status}


def _pdf(app: dict, field: str, title: str) -> Response:
    text = (app or {}).get(field) or ""
    pdf = documents.render_pdf(title, text)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{title}.pdf"'})


@router.get("/{app_id:int}/cv")
async def download_cv(app_id: int):
    app = await tracker.get(app_id)
    if not app:
        return {"error": "not found"}
    return _pdf(app, "cv_text", f"CV_{app.get('company','')}")


@router.get("/{app_id:int}/cover")
async def download_cover(app_id: int):
    app = await tracker.get(app_id)
    if not app:
        return {"error": "not found"}
    return _pdf(app, "cover_text", f"CoverLetter_{app.get('company','')}")
