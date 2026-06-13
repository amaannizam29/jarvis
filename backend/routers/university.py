"""University Copilot API."""
from fastapi import APIRouter
from pydantic import BaseModel

from university import tools

router = APIRouter(prefix="/university", tags=["university"])


class TextIn(BaseModel):
    text: str


class ExamIn(BaseModel):
    topic: str
    text: str = ""


class FormulaIn(BaseModel):
    expression: str
    context: str = ""


class AssignmentIn(BaseModel):
    title: str
    course: str = ""
    due_date: str | None = None
    notes: str = ""


class StatusIn(BaseModel):
    status: str


@router.post("/summarize")
async def summarize(body: TextIn):
    return {"summary": await tools.summarize_lecture(body.text)}


@router.post("/exam-prep")
async def exam_prep(body: ExamIn):
    return {"plan": await tools.exam_prep(body.topic, body.text)}


@router.post("/formula")
async def formula(body: FormulaIn):
    return {"explanation": await tools.explain_formula(body.expression, body.context)}


@router.get("/assignments")
async def list_assignments(status: str | None = None):
    return {"assignments": await tools.list_assignments(status)}


@router.post("/assignments")
async def add_assignment(body: AssignmentIn):
    aid = await tools.add_assignment(body.title, body.course, body.due_date, body.notes)
    return {"id": aid}


@router.patch("/assignments/{aid:int}")
async def update_assignment(aid: int, body: StatusIn):
    return {"updated": await tools.set_assignment_status(aid, body.status)}
