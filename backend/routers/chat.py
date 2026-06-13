from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel

from config import settings
from agents.base_agent import run_agent
from memory.manager import memory_manager
from memory.store import save_conversation

router = APIRouter(prefix="/agent", tags=["agent"])


class AgentRequest(BaseModel):
    message: str
    user_id: int = settings.default_user_id


@router.post("/chat")
async def agent_chat(req: AgentRequest, background_tasks: BackgroundTasks):
    response = await run_agent(req.message, req.user_id)

    turn = [
        {"role": "user", "content": req.message},
        {"role": "assistant", "content": response},
    ]
    await save_conversation(req.user_id, turn)
    background_tasks.add_task(
        memory_manager.extract_and_store,
        req.user_id,
        f"User: {req.message}\nAssistant: {response}",
    )

    return {"response": response}
