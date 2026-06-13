"""Generate a tailored CV and cover letter from the saved profile + a job,
compute an ATS keyword report, and render clean PDFs (xhtml2pdf, lazy import)."""
import html as _html
import io

from clients import llm
from config import settings
from careeros.scoring import extract_job_skills

CV_PROMPT = (
    "Write a concise one-page CV tailored to this job. Use ONLY facts from the profile; "
    "do not invent anything. Emphasize the skills and experience that match the job. "
    "Use these plain sections with simple headers and short bullet lines: "
    "Summary, Skills, Experience, Projects, Education. No markdown symbols, no tables.\n\n"
)
COVER_PROMPT = (
    "Write a professional cover letter, max 230 words, for the named person applying to this "
    "role. Use ONLY facts from the profile. Tie 2-3 concrete strengths to the job. "
    "Direct, no clichs, no placeholders.\n\n"
)


async def _ask(prompt: str, max_tokens: int) -> str:
    resp = await llm.chat.completions.create(
        model=settings.llm_model, max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}])
    return (resp.choices[0].message.content or "").strip()


def _job_blob(job: dict) -> str:
    return f"Job: {job.get('title','')} at {job.get('company','')} ({job.get('location','')})\n" \
           f"Details: {job.get('description','')}"


async def generate_cv(profile: dict, job: dict) -> str:
    return await _ask(CV_PROMPT + f"Profile:\n{profile}\n\n{_job_blob(job)}", 1400)


async def generate_cover_letter(profile: dict, job: dict) -> str:
    name = (profile or {}).get("name", "the applicant")
    return await _ask(COVER_PROMPT + f"Applicant: {name}\nProfile:\n{profile}\n\n{_job_blob(job)}", 700)


def ats_report(cv_text: str, job: dict) -> dict:
    job_kw = extract_job_skills(f"{job.get('title','')} {job.get('description','')}")
    cv_kw = extract_job_skills(cv_text)
    present = sorted(job_kw & cv_kw)
    missing = sorted(job_kw - cv_kw)
    score = round(100 * len(present) / len(job_kw)) if job_kw else 100
    return {"ats_score": score, "present": present, "missing": missing}


def _to_html(title: str, body_text: str) -> str:
    safe = _html.escape(body_text)
    paras = "".join(f"<p>{line}</p>" if line.strip() else "<br/>" for line in safe.split("\n"))
    return f"""<html><head><meta charset="utf-8"><style>
      @page {{ size: A4; margin: 2cm; }}
      body {{ font-family: Helvetica, Arial, sans-serif; font-size: 10.5pt; color: #111; line-height: 1.4; }}
      h1 {{ font-size: 16pt; margin: 0 0 8pt; }} p {{ margin: 0 0 4pt; }}
    </style></head><body><h1>{_html.escape(title)}</h1>{paras}</body></html>"""


def render_pdf(title: str, body_text: str) -> bytes:
    from xhtml2pdf import pisa
    buf = io.BytesIO()
    pisa.CreatePDF(src=_to_html(title, body_text), dest=buf, encoding="utf-8")
    return buf.getvalue()
