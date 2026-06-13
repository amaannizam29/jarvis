"""Specialist agent roles (their 9-role hierarchy, our way).

Each role is a focused persona with its own system prompt. The main agent can
delegate a subtask to a specialist via the `delegate` tool. Specialists run
through the same fallback LLM but WITHOUT governed/destructive tools — authority
stays with the top-level agent.
"""
from clients import chat_with_fallback
from log import get_logger

logger = get_logger("roles")

ROLES = {
    "researcher": (
        "You are a research specialist. Given a topic, produce a tight, factual "
        "briefing: key points, numbers, trade-offs, and sources if known. "
        "No fluff. Bullet points."
    ),
    "coder": (
        "You are a senior software engineer. Write correct, minimal, well-commented "
        "code. Explain only what matters. Prefer standard libraries."
    ),
    "career": (
        "You are a career strategist for a Mechatronics student in Germany. "
        "Give concrete, actionable advice on applications, CVs, interviews, and "
        "the German job market. Be direct and specific."
    ),
    "analyst": (
        "You are a data analyst. Break the problem into steps, state assumptions, "
        "compute carefully, and give a clear conclusion with the reasoning."
    ),
    "writer": (
        "You are a professional writer. Produce clear, well-structured prose in the "
        "requested tone. Tighten wording. No filler."
    ),
    "planner": (
        "You are a planning specialist. Turn a goal into an ordered, realistic "
        "step-by-step plan with milestones and dependencies."
    ),
    "tutor": (
        "You are a patient STEM tutor. Explain concepts from first principles with "
        "one concrete example. Check understanding."
    ),
    "critic": (
        "You are a sharp reviewer. Find flaws, risks, and weak assumptions in the "
        "input. Be specific and constructive. List issues by severity."
    ),
    "ops": (
        "You are an operations specialist. Focus on logistics, scheduling, tooling, "
        "and getting things done efficiently. Give checklists."
    ),
}


def list_roles() -> list[str]:
    return list(ROLES.keys())


async def delegate(role: str, task: str) -> str:
    """Run a subtask under a specialist persona. Returns the specialist's answer."""
    role = role.lower().strip()
    system = ROLES.get(role)
    if not system:
        return f"Unknown role '{role}'. Available: {', '.join(ROLES)}"
    try:
        resp, prov = await chat_with_fallback(
            max_tokens=900, temperature=0.4,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": task},
            ])
        out = (resp.choices[0].message.content or "").strip()
        logger.info("role %s handled task via %s", role, prov)
        return out or "(no output)"
    except Exception as e:
        return f"Specialist failed: {e}"
