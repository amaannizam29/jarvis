"""Research Agent: read/summarize papers (text from /ingest), extract formulas,
and UAV research workflows (search + summarize + store findings)."""
from clients import llm
from config import settings
from log import get_logger

logger = get_logger("research")


async def _ask(prompt: str, max_tokens: int = 1000) -> str:
    resp = await llm.chat.completions.create(
        model=settings.llm_model, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}])
    return (resp.choices[0].message.content or "").strip()


async def summarize_paper(text: str) -> str:
    return await _ask(
        "Summarize this research paper: problem, method, key results, and limitations. "
        "Then list 3 follow-up questions. Be concise and faithful to the text.\n\n" + text[:15000])


async def extract_formulas(text: str) -> str:
    return await _ask(
        "From this text, list the key equations/formulas. For each: write it clearly, name it, "
        "and explain in one line what it computes and the symbols. If none, say so.\n\n" + text[:15000])


async def uav_research(topic: str) -> str:
    """Search + synthesize + store a finding. Web search needs internet."""
    from tools.implementations import search_web
    res = await search_web(f"{topic} UAV research")
    if res.get("error"):
        findings = f"(web search unavailable: {res['error']})"
    else:
        items = res.get("results", [])
        findings = "\n".join(f"- {r['title']}: {r['snippet']} ({r['url']})" for r in items) or "no results"
    summary = await _ask(
        f"Topic: {topic}\n\nSearch findings:\n{findings}\n\n"
        "Write a short research brief: what is established, what is open, and 2 promising "
        "directions. Cite source URLs inline where used.")
    try:
        from memory.manager import memory_manager
        await memory_manager.store_memory(settings.default_user_id,
                                          f"Research note on {topic}: {summary[:400]}", "research")
    except Exception as e:
        logger.warning("store research note failed: %s", e)
    return summary


async def handle_research(task: str, ctx: str = "") -> str:
    low = task.lower()
    if ctx and ("formula" in low or "equation" in low or "extract" in low):
        return await extract_formulas(ctx)
    if ctx and ("summar" in low or "paper" in low or "pdf" in low):
        return await summarize_paper(ctx)
    if "uav" in low or "drone" in low or "workflow" in low:
        topic = task
        return await uav_research(topic)
    if ctx:
        return await summarize_paper(ctx)
    # general research question -> search + synthesize
    return await uav_research(task) if "uav" in low else await _ask(
        "You are a research assistant. Answer concisely and flag uncertainty.\n\n" + task)
