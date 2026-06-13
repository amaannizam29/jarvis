"""Dev Agent: build a complete multi-file project from a plain-English description.

Asks the LLM to produce a structured JSON plan, creates all files,
packages them as a zip, and returns a download URL.
"""
import json
import os
import re
import shutil
import tempfile
import time
import zipfile

from clients import llm
from config import settings
from log import get_logger

logger = get_logger("dev_agent")

PLAN_PROMPT = """\
You are an expert software engineer. The user wants you to build a project.
Respond ONLY with a JSON object (no markdown, no explanation) in this exact structure:
{{
  "project_name": "snake_case_name",
  "description": "one-line description",
  "files": [
    {{"path": "relative/path/file.py", "content": "full file content here"}},
    {{"path": "requirements.txt", "content": "dep1\\ndep2\\n"}},
    {{"path": "README.md", "content": "# Project\\n..."}}
  ],
  "run_command": "python main.py",
  "install_command": "pip install -r requirements.txt"
}}

Project request: {description}
Language preference: {language}

Include: all necessary files, requirements.txt or package.json, README.md with setup instructions.
Make the code production-quality, well-commented, and immediately runnable.
"""


async def build_project(description: str, language: str = "python") -> dict:
    logger.info("dev_agent: building '%s' in %s", description[:60], language)
    start = time.monotonic()

    # Step 1: LLM generates the plan
    prompt = PLAN_PROMPT.format(description=description, language=language)
    try:
        resp = await llm.chat.completions.create(
            model=settings.llm_model,
            max_tokens=4096,
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        return {"error": f"LLM failed: {e}"}

    # Strip markdown fences if model added them
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    # Step 2: Parse the plan
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        # Try to extract JSON from the response
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                plan = json.loads(m.group())
            except Exception:
                return {"error": "LLM returned unparseable JSON.", "raw": raw[:500]}
        else:
            return {"error": "No JSON found in LLM response.", "raw": raw[:500]}

    files = plan.get("files", [])
    if not files:
        return {"error": "LLM produced no files."}

    # Step 3: Write files to a temp directory
    project_name = re.sub(r"[^a-z0-9_-]", "_", plan.get("project_name", "jarvis_project").lower())
    tmp_dir = tempfile.mkdtemp(prefix="jarvis_dev_")
    project_dir = os.path.join(tmp_dir, project_name)
    os.makedirs(project_dir, exist_ok=True)

    created = []
    for f in files:
        rel = f.get("path", "").lstrip("/\\")
        if not rel:
            continue
        full = os.path.join(project_dir, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        try:
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(f.get("content", ""))
            created.append(rel)
        except Exception as e:
            logger.warning("could not write %s: %s", rel, e)

    # Step 4: Zip it
    zip_path = os.path.join(tmp_dir, f"{project_name}.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, fnames in os.walk(project_dir):
            for fname in fnames:
                full = os.path.join(root, fname)
                arc  = os.path.relpath(full, tmp_dir)
                z.write(full, arc)

    elapsed = round(time.monotonic() - start, 1)
    logger.info("dev_agent: built %d files in %.1fs", len(created), elapsed)

    return {
        "project_name": project_name,
        "description": plan.get("description", description),
        "files_created": created,
        "run_command": plan.get("run_command", ""),
        "install_command": plan.get("install_command", ""),
        "zip_path": zip_path,
        "elapsed_s": elapsed,
    }
