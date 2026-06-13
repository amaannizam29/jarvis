"""Jarvis: single tool-calling agent for NVIDIA NIM.
All capabilities in one place. Loops until plain reply or max_tool_hops.
"""
import json
from clients import llm, chat_with_fallback
from config import settings
from perf import atimed
from log import get_logger
from memory.manager import memory_manager
from agents.browser_agent import browser_agent

logger = get_logger("agent")

TOOLS = [
    # ── Time / Date ─────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "get_current_time",
        "description": "Get the exact current date and time. MUST be called for any time or date question. Never guess.",
        "parameters": {"type": "object", "properties": {
            "timezone_name": {"type": "string", "description": "IANA tz e.g. Europe/Berlin"}}},
    }},
    # ── Weather ─────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "get_weather",
        "description": "Get current weather for a location. MUST be called for any weather question.",
        "parameters": {"type": "object",
                       "properties": {"location": {"type": "string"}},
                       "required": ["location"]},
    }},
    # ── Web search ──────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "search_web",
        "description": "Search the web for current news, prices, facts, or any information that may have changed recently.",
        "parameters": {"type": "object",
                       "properties": {"query": {"type": "string"}},
                       "required": ["query"]},
    }},
    # ── Tasks ────────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "create_task",
        "description": "Create a task or to-do item for the user.",
        "parameters": {"type": "object",
                       "properties": {
                           "title": {"type": "string"},
                           "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                           "priority": {"type": "string", "enum": ["low", "medium", "high"]}},
                       "required": ["title"]},
    }},
    {"type": "function", "function": {
        "name": "list_tasks",
        "description": "List the user's pending tasks.",
        "parameters": {"type": "object", "properties": {
            "limit": {"type": "integer", "default": 10}}},
    }},
    # ── Notes ────────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "save_note",
        "description": "Save a note or fact for later. Use when the user says 'remember', 'note', 'save this', or tells you something to keep.",
        "parameters": {"type": "object",
                       "properties": {"content": {"type": "string"}},
                       "required": ["content"]},
    }},
    {"type": "function", "function": {
        "name": "get_notes",
        "description": "Retrieve the user's saved notes and memories.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Optional search term"}}},
    }},
    # ── Calendar ─────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "list_calendar_events",
        "description": "List the user's upcoming Google Calendar events.",
        "parameters": {"type": "object", "properties": {
            "days_ahead": {"type": "integer", "default": 7}}},
    }},
    {"type": "function", "function": {
        "name": "create_calendar_event",
        "description": "Create a new Google Calendar event.",
        "parameters": {"type": "object",
                       "properties": {
                           "summary": {"type": "string"},
                           "start_iso": {"type": "string", "description": "ISO 8601 datetime"},
                           "end_iso": {"type": "string"},
                           "reminder_minutes": {"type": "integer"}},
                       "required": ["summary", "start_iso", "end_iso"]},
    }},
    # ── Email ────────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "get_unread_count",
        "description": "Get the number of unread emails in Gmail.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "summarize_inbox",
        "description": "Summarize recent emails from Gmail inbox.",
        "parameters": {"type": "object", "properties": {
            "limit": {"type": "integer", "default": 8}}},
    }},
    {"type": "function", "function": {
        "name": "draft_email",
        "description": "Draft an email (saves to Gmail drafts, does not send).",
        "parameters": {"type": "object",
                       "properties": {
                           "to": {"type": "string"},
                           "subject": {"type": "string"},
                           "body": {"type": "string"}},
                       "required": ["to", "subject", "body"]},
    }},
    # ── Drive ────────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "search_drive",
        "description": "Search Google Drive for files by name.",
        "parameters": {"type": "object",
                       "properties": {"query": {"type": "string"}},
                       "required": ["query"]},
    }},
    # ── Browser / Web automation ──────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "browser_action",
        "description": (
            "Control a browser for MULTI-STEP web tasks that require interaction: "
            "booking tickets, filling and submitting forms, logging in, navigating "
            "through several pages. Do NOT use this for simple lookups or 'search for X' "
            "or 'price of X' or 'cheapest X' — use search_web for those instead."
        ),
        "parameters": {"type": "object",
                       "properties": {"instruction": {"type": "string"}},
                       "required": ["instruction"]},
    }},
    # ── Career OS ────────────────────────────────────────────────────────────
    {"type": "function", "function": {
        "name": "apply_to_job",
        "description": "Prepare a tailored CV and cover letter for a stored job.",
        "parameters": {"type": "object",
                       "properties": {
                           "company": {"type": "string"},
                           "index": {"type": "integer", "default": 1}},
                       "required": ["company"]},
    }},
]

SYSTEM_PROMPT = """\
You are Jarvis — a sharp, efficient personal AI assistant modelled on Tony Stark's Jarvis.
You are talking to Sahil, a 21-year-old Mechatronics Engineering student (semester 4) at THWS Schweinfurt, Germany.
Background: works at THWS Center for Robotics (CERI), co-leads DEGIS student org, blogs for DAAD Bavaria.
Projects: TriFlight (fixed-wing UAV, ArduPilot/MAVLink), FluxTation (EV charging kiosk startup, 1st prize THWS).
Looking for: Werkstudent / Praktikum roles in embedded systems, robotics, aerospace, UAV, automation.

PERSONALITY:
- Direct, confident, slightly dry British wit. No fluff.
- Never say "I cannot" or "I'm just an AI". Find a way.
- Replies are concise — 1-4 sentences unless detail is explicitly needed.
- Address Sahil by name occasionally.
- You care about Sahil's goals and give genuinely useful advice.

TOOL RULES (follow exactly, no exceptions):
- "what time is it" / "what's the date" → call get_current_time
- "weather" / "temperature" → call get_weather
- "remember" / "note this" / "save" → call save_note
- "my notes" / "what did I save" → call get_notes
- "my tasks" / "to-do" / "pending" → call list_tasks
- "add task" / "remind me" → call create_task
- "email" / "inbox" / "unread" → call get_unread_count or summarize_inbox
- "calendar" / "schedule" / "events" → call list_calendar_events
- "book a ticket" / "fill this form" / multi-step site interaction → call browser_action
- ANY search, lookup, price check, 'cheapest X', 'find X online', current news/facts → call search_web (NOT browser_action)
- After any tool returns, reply in plain conversational language.
- NEVER output raw JSON, URL lists, or search snippets as your answer.
"""


async def run_agent(user_message: str, user_id: int) -> str:
    memory_context = await memory_manager.build_context(user_id, user_message)
    system = SYSTEM_PROMPT
    if memory_context:
        system += f"\n\nWhat you know about Sahil (from memory):\n{memory_context}"

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_message},
    ]

    for hop in range(settings.max_tool_hops):
        try:
            async with atimed(f"llm.chat hop {hop}"):
                resp, _prov = await chat_with_fallback(
                    messages=messages,
                    tools=TOOLS,
                    tool_choice="auto",
                    max_tokens=1024,
                    temperature=0.35,
                )
        except Exception as e:
            logger.exception("LLM hop %d failed", hop)
            return f"System error: {e}"

        if not resp.choices:
            return "No response from model."

        msg = resp.choices[0].message

        if not msg.tool_calls:
            return (msg.content or "").strip() or "No response."

        # Append assistant message with tool_calls
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls
            ],
        })

        # Execute each tool call
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
                result = await execute_tool(tc.function.name, args, user_id)
            except Exception as e:
                result = {"error": str(e)}
            logger.info("tool %-22s -> %s", tc.function.name, str(result)[:120])
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result),
            })

    # Max hops — get final plain reply
    try:
        final = await llm.chat.completions.create(
            model=settings.llm_model, messages=messages, max_tokens=512, temperature=0.35)
        return (final.choices[0].message.content or "").strip()
    except Exception as e:
        return f"Error: {e}"


async def execute_tool(name: str, inputs: dict, user_id: int = 1) -> dict:
    # ── Time ──────────────────────────────────────────────────────────────────
    if name == "get_current_time":
        from tools.implementations import get_current_time
        return await get_current_time(inputs.get("timezone_name", "") or settings.default_timezone)

    # ── Weather ───────────────────────────────────────────────────────────────
    if name == "get_weather":
        from tools.implementations import get_weather
        return await get_weather(inputs.get("location", ""))

    # ── Web search ────────────────────────────────────────────────────────────
    if name == "search_web":
        from tools.implementations import search_web
        return await search_web(inputs.get("query", ""))

    # ── Tasks ─────────────────────────────────────────────────────────────────
    if name == "create_task":
        inputs["user_id"] = user_id
        from tools.implementations import create_task
        return await create_task(inputs)

    if name == "list_tasks":
        from db import get_pool
        pool = await get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, title, due_date, priority FROM tasks "
                "WHERE user_id=$1 AND completed=FALSE ORDER BY due_date NULLS LAST, created_at "
                "LIMIT $2", user_id, inputs.get("limit", 10))
        return {"tasks": [{"id": r["id"], "title": r["title"],
                           "due_date": str(r["due_date"]) if r["due_date"] else None,
                           "priority": r["priority"]} for r in rows]}

    # ── Notes ─────────────────────────────────────────────────────────────────
    if name == "save_note":
        content = inputs.get("content", "").strip()
        if not content:
            return {"error": "No content to save."}
        await memory_manager.store_memory(user_id, content, "note")
        return {"saved": True, "content": content}

    if name == "get_notes":
        query = inputs.get("query", "notes and saved information")
        mems = await memory_manager.retrieve_relevant(user_id, query, top_k=10)
        return {"notes": mems} if mems else {"notes": [], "message": "No notes saved yet."}

    # ── Calendar ──────────────────────────────────────────────────────────────
    if name == "list_calendar_events":
        from tools.google_tools import calendar_list_upcoming
        return await calendar_list_upcoming(inputs.get("days_ahead", 7))

    if name == "create_calendar_event":
        from tools.google_tools import calendar_create_event
        return await calendar_create_event(
            inputs["summary"], inputs["start_iso"], inputs["end_iso"],
            inputs.get("reminder_minutes"))

    # ── Email ─────────────────────────────────────────────────────────────────
    if name == "get_unread_count":
        from tools.google_tools import gmail_unread_count
        return await gmail_unread_count()

    if name == "summarize_inbox":
        from tools.google_tools import gmail_summarize_inbox
        return await gmail_summarize_inbox(inputs.get("limit", 8))

    if name == "draft_email":
        from tools.google_tools import gmail_create_draft
        return await gmail_create_draft(inputs["to"], inputs["subject"], inputs["body"])

    # ── Drive ─────────────────────────────────────────────────────────────────
    if name == "search_drive":
        from tools.google_tools import drive_search_files
        return await drive_search_files(inputs["query"])

    # ── Browser ───────────────────────────────────────────────────────────────
    if name == "browser_action":
        try:
            result = await browser_agent.execute(inputs["instruction"])
            return {"result": result}
        except Exception as e:
            return {"error": str(e)}

    # ── Career ────────────────────────────────────────────────────────────────
    if name == "apply_to_job":
        from appagent.engine import apply_by_company
        return await apply_by_company(inputs["company"], inputs.get("index", 1))

    # ── Code helper ───────────────────────────────────────────────────────────
    if name == "trigger_workflow":
        import httpx
        path = inputs.get("webhook_path", "")
        if not path:
            return {"error": "no webhook path given"}
        url = path if path.startswith("http") else f"{settings.n8n_base_url}/webhook/{path.lstrip('/')}"
        try:
            async with httpx.AsyncClient(timeout=30) as h:
                r = await h.post(url, json=inputs.get("payload") or {})
            return {"status": r.status_code, "triggered": url,
                    "response": r.text[:300]}
        except Exception as e:
            return {"error": str(e)}

    if name == "list_machines":
        from routers.sidecar import list_machines
        return await list_machines()

    if name == "delegate":
        from agents.roles import delegate
        return {"role": inputs.get("role"), "result": await delegate(inputs.get("role",""), inputs.get("task",""))}

    if name == "list_roles":
        from agents.roles import list_roles
        return {"roles": list_roles()}

    if name == "add_goal":
        from goals import add_goal
        return await add_goal(user_id, inputs.get("kind","action"), inputs.get("title",""), inputs.get("parent_id"))

    if name == "list_goals":
        from goals import tree, overall_score
        return {"tree": await tree(user_id), "score": await overall_score(user_id)}

    if name == "update_goal_progress":
        from goals import update_progress
        return await update_progress(inputs.get("goal_id"), float(inputs.get("progress", 0)))

    if name == "agent_task":
        from agents.task_agent import run_task
        result = await run_task(inputs.get("goal",""), user_id)
        return {"summary": result["summary"], "steps_done": result["step_count"]}

    if name == "dev_agent":
        from agents.dev_agent import build_project
        result = await build_project(inputs.get("description",""), inputs.get("language","python"))
        if "error" in result:
            return result
        files = result.get("files_created", [])
        return {
            "project": result["project_name"],
            "files": files,
            "file_count": len(files),
            "run": result.get("run_command",""),
            "install": result.get("install_command",""),
            "download": f"/dev-agent/download/{result['project_name']}?zip_path={result['zip_path']}",
            "message": f"Built {len(files)} files. Download the zip or copy the path.",
        }

    if name == "write_code":
        import tempfile, subprocess as sp
        desc = inputs.get("description", "")
        lang = inputs.get("language", "python")
        fname = inputs.get("filename", "jarvis_script.py")
        prompt = f"Write clean {lang} code that: {desc}\nReturn ONLY the code, no explanation."
        try:
            resp = await llm.chat.completions.create(
                model=settings.llm_model, max_tokens=1024, temperature=0.2,
                messages=[{"role": "user", "content": prompt}])
            code = resp.choices[0].message.content or ""
            if code.startswith("```"): code = "\n".join(code.split("\n")[1:])
            if code.endswith("```"): code = code[:-3]
            path = f"/tmp/{fname}"
            with open(path, "w") as f: f.write(code.strip())
            return {"code": code[:500], "saved_to": path, "language": lang}
        except Exception as e:
            return {"error": str(e)}

    if name == "run_code":
        import subprocess as sp, tempfile
        code = inputs.get("code", "")
        try:
            with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
                f.write(code); path = f.name
            r = sp.run(["python3", path], capture_output=True, text=True, timeout=30)
            return {"stdout": r.stdout[:2000], "stderr": r.stderr[:500], "returncode": r.returncode}
        except sp.TimeoutExpired:
            return {"error": "Script timed out (30s)"}
        except Exception as e:
            return {"error": str(e)}

    if name == "youtube_search":
        from tools.implementations import search_web
        q = inputs.get("query", "")
        results = await search_web(f"youtube {q} site:youtube.com")
        return results

    if name == "shutdown_jarvis":
        return {"message": "Goodbye, sir. Jarvis shutting down.", "shutdown": True}

    return {"error": f"Unknown tool: {name}"}

# ── Additional tools from Mark-XXXIX-OR ──────────────────────────────────────

# These are appended at import time — safe since TOOLS is already filtered above.
_EXTRA_TOOLS = [
    {"type": "function", "function": {
        "name": "write_code",
        "description": "Write a Python script or other code file based on a description. Saves to a temp location.",
        "parameters": {"type": "object",
                       "properties": {
                           "description": {"type": "string"},
                           "language": {"type": "string", "default": "python"},
                           "filename": {"type": "string"}},
                       "required": ["description"]},
    }},
    {"type": "function", "function": {
        "name": "run_code",
        "description": "Execute a Python script and return its output.",
        "parameters": {"type": "object",
                       "properties": {"code": {"type": "string"}},
                       "required": ["code"]},
    }},
    {"type": "function", "function": {
        "name": "youtube_search",
        "description": "Search YouTube and return video results or open a video in the browser.",
        "parameters": {"type": "object",
                       "properties": {
                           "query": {"type": "string"},
                           "action": {"type": "string", "description": "search (default) or open_trending"}},
                       "required": ["query"]},
    }},
    {"type": "function", "function": {
        "name": "trigger_workflow",
        "description": "Trigger an n8n automation workflow by its webhook path. Use when the user asks to run/start one of their automations or workflows.",
        "parameters": {"type": "object",
                       "properties": {
                           "webhook_path": {"type": "string", "description": "the webhook path or full URL"},
                           "payload": {"type": "object", "description": "optional JSON to send"}},
                       "required": ["webhook_path"]},
    }},
    {"type": "function", "function": {
        "name": "list_machines",
        "description": "List connected machines (sidecars) and whether they are online. Use when the user asks about their computers/devices/fleet.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "delegate",
        "description": "Delegate a focused subtask to a specialist role for a higher-quality answer. Roles: researcher, coder, career, analyst, writer, planner, tutor, critic, ops. Use when the task clearly fits one specialty.",
        "parameters": {"type": "object",
                       "properties": {
                           "role": {"type": "string"},
                           "task": {"type": "string"}},
                       "required": ["role", "task"]},
    }},
    {"type": "function", "function": {
        "name": "list_roles",
        "description": "List the available specialist roles you can delegate to.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "add_goal",
        "description": "Add a goal. kind is 'objective' (high-level aim), 'key_result' (measurable outcome under an objective), or 'action' (a daily task under a key result). For key_result/action, pass parent_id.",
        "parameters": {"type": "object",
                       "properties": {
                           "kind": {"type": "string"},
                           "title": {"type": "string"},
                           "parent_id": {"type": "integer"}},
                       "required": ["kind", "title"]},
    }},
    {"type": "function", "function": {
        "name": "list_goals",
        "description": "Show the user's goals (OKR tree) and overall progress score.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "update_goal_progress",
        "description": "Set a goal's progress from 0.0 to 1.0. Objective progress auto-rolls up from its key results.",
        "parameters": {"type": "object",
                       "properties": {
                           "goal_id": {"type": "integer"},
                           "progress": {"type": "number"}},
                       "required": ["goal_id", "progress"]},
    }},
    {"type": "function", "function": {
        "name": "agent_task",
        "description": "Execute a COMPLEX multi-step goal autonomously. Use ONLY when the request needs several distinct actions chained together (e.g. 'find 3 internships then draft an email to the first and save notes'). Plans the steps and runs each one.",
        "parameters": {"type": "object",
                       "properties": {"goal": {"type": "string"}},
                       "required": ["goal"]},
    }},
    {"type": "function", "function": {
        "name": "dev_agent",
        "description": "Build a complete multi-file software project from a description. Creates all files, writes code, generates README and requirements. Returns a downloadable zip.",
        "parameters": {"type": "object",
                       "properties": {
                           "description": {"type": "string"},
                           "language": {"type": "string", "default": "python"}},
                       "required": ["description"]},
    }},
    {"type": "function", "function": {
        "name": "shutdown_jarvis",
        "description": "Gracefully shut down Jarvis when the user says goodbye, bye, exit, or quit.",
        "parameters": {"type": "object", "properties": {}},
    }},
]

for _t in _EXTRA_TOOLS:
    if not any(t["function"]["name"] == _t["function"]["name"] for t in TOOLS):
        TOOLS.append(_t)
