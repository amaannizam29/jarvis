"""Autonomous multi-step task agent.

Takes a complex goal, asks the LLM to break it into ordered steps,
then executes each step through the main tool-calling agent, feeding
results forward. Returns a summary of what was done.

Example goal: "Find 3 UAV internships in Bavaria, then draft an email
to the first one and save a note with all three."
"""
import json

from clients import llm
from config import settings
from log import get_logger

logger = get_logger("task_agent")

PLAN_PROMPT = """\
Break this goal into a short ordered list of concrete steps (max 6).
Each step must be a single action Jarvis can do with its tools
(search web, list/create tasks, save/get notes, calendar, email, browser, apply to job, dev project).
Respond ONLY with a JSON array of step strings, no explanation.

Goal: {goal}
"""

SUMMARY_PROMPT = """\
You executed these steps for Sahil. Summarise what was accomplished in 2-4 sentences,
plain and direct. Mention any step that failed.

Steps and results:
{log}
"""


async def run_task(goal: str, user_id: int) -> dict:
    logger.info("task_agent goal: %s", goal[:80])

    # Step 1: plan
    try:
        resp = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=512, temperature=0.3,
            messages=[{"role": "user", "content": PLAN_PROMPT.format(goal=goal)}])
        raw = (resp.choices[0].message.content or "[]").strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1].lstrip("json").strip()
        steps = json.loads(raw)
        if not isinstance(steps, list):
            steps = [goal]
    except Exception as e:
        logger.warning("plan failed, single step: %s", e)
        steps = [goal]

    steps = [str(s) for s in steps][:6]

    # Step 2: execute each step via the main agent
    from agents.base_agent import run_agent
    results = []
    for i, step in enumerate(steps, 1):
        try:
            out = await run_agent(step, user_id)
        except Exception as e:
            out = f"FAILED: {e}"
        results.append({"step": step, "result": out})
        logger.info("step %d/%d done", i, len(steps))

    # Step 3: summarise
    log_text = "\n".join(f"{i}. {r['step']}\n   -> {r['result'][:200]}" for i, r in enumerate(results, 1))
    try:
        sresp = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=400, temperature=0.3,
            messages=[{"role": "user", "content": SUMMARY_PROMPT.format(log=log_text)}])
        summary = (sresp.choices[0].message.content or "").strip()
    except Exception:
        summary = f"Completed {len(results)} steps."

    return {"goal": goal, "steps": results, "summary": summary, "step_count": len(results)}
