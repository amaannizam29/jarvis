"""Gmail / Calendar / Drive tools. All calls run off-thread (the Google client is
blocking). Every function returns {"error": ...} cleanly if Google is not connected
or the call fails, so the agent and briefing degrade gracefully."""
import asyncio
import base64
from datetime import datetime, timezone
from email.mime.text import MIMEText

from config import settings
from google_oauth import get_service
from log import get_logger

logger = get_logger("gtools")

INTERN_QUERY = ("(internship OR praktikum OR werkstudent OR \"working student\" OR "
                "thesis OR abschlussarbeit) newer_than:30d")


# ---------- Gmail ----------
async def gmail_unread_count() -> dict:
    svc = await get_service("gmail", "v1")
    if not svc:
        return {"error": "Google not connected"}

    def run():
        r = svc.users().messages().list(userId="me", q="is:unread in:inbox", maxResults=1).execute()
        return r.get("resultSizeEstimate", 0)
    try:
        return {"unread": await asyncio.to_thread(run)}
    except Exception as e:
        return {"error": str(e)}


def _headers(msg, *names):
    out = {}
    for h in msg.get("payload", {}).get("headers", []):
        if h["name"] in names:
            out[h["name"]] = h["value"]
    return out


async def _list_messages(query: str, limit: int) -> list[dict]:
    svc = await get_service("gmail", "v1")
    if not svc:
        return []

    def run():
        lst = svc.users().messages().list(userId="me", q=query, maxResults=limit).execute()
        items = []
        for m in lst.get("messages", []):
            full = svc.users().messages().get(
                userId="me", id=m["id"], format="metadata",
                metadataHeaders=["From", "Subject", "Date"]).execute()
            hdr = _headers(full, "From", "Subject", "Date")
            items.append({"from": hdr.get("From", ""), "subject": hdr.get("Subject", "(no subject)"),
                          "date": hdr.get("Date", ""), "snippet": full.get("snippet", "")})
        return items
    try:
        return await asyncio.to_thread(run)
    except Exception as e:
        logger.warning("gmail list failed: %s", e)
        return []


async def gmail_summarize_inbox(limit: int = 8) -> dict:
    msgs = await _list_messages("in:inbox", limit)
    if not msgs:
        return {"messages": [], "note": "No messages or Google not connected."}
    return {"messages": msgs}


async def gmail_unread_important(limit: int = 8) -> dict:
    return {"messages": await _list_messages("is:unread (is:important OR in:inbox)", limit)}


async def gmail_detect_internships(limit: int = 15) -> dict:
    return {"messages": await _list_messages(INTERN_QUERY, limit)}


async def gmail_create_draft(to: str, subject: str, body: str) -> dict:
    svc = await get_service("gmail", "v1")
    if not svc:
        return {"error": "Google not connected"}

    def run():
        mime = MIMEText(body)
        mime["to"] = to
        mime["subject"] = subject
        raw = base64.urlsafe_b64encode(mime.as_bytes()).decode()
        d = svc.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
        return d.get("id")
    try:
        return {"draft_id": await asyncio.to_thread(run), "to": to, "subject": subject}
    except Exception as e:
        return {"error": str(e)}


# ---------- Calendar ----------
async def calendar_create_event(summary: str, start_iso: str, end_iso: str,
                                reminder_minutes: int | None = None) -> dict:
    svc = await get_service("calendar", "v3")
    if not svc:
        return {"error": "Google not connected"}
    event = {
        "summary": summary,
        "start": {"dateTime": start_iso, "timeZone": settings.default_timezone},
        "end": {"dateTime": end_iso, "timeZone": settings.default_timezone},
    }
    if reminder_minutes is not None:
        event["reminders"] = {"useDefault": False,
                              "overrides": [{"method": "popup", "minutes": reminder_minutes}]}

    def run():
        return svc.events().insert(calendarId=settings.google_calendar_id, body=event).execute()
    try:
        ev = await asyncio.to_thread(run)
        return {"id": ev.get("id"), "summary": ev.get("summary"), "link": ev.get("htmlLink")}
    except Exception as e:
        return {"error": str(e)}


async def calendar_list_upcoming(max_results: int = 10) -> dict:
    svc = await get_service("calendar", "v3")
    if not svc:
        return {"error": "Google not connected"}
    now = datetime.now(timezone.utc).isoformat()

    def run():
        r = svc.events().list(calendarId=settings.google_calendar_id, timeMin=now,
                              maxResults=max_results, singleEvents=True, orderBy="startTime").execute()
        return [{"summary": e.get("summary", "(no title)"),
                 "start": e["start"].get("dateTime", e["start"].get("date", "")),
                 "location": e.get("location", "")} for e in r.get("items", [])]
    try:
        return {"events": await asyncio.to_thread(run)}
    except Exception as e:
        return {"error": str(e)}


# ---------- Drive ----------
async def drive_search_files(query: str, limit: int = 10) -> dict:
    svc = await get_service("drive", "v3")
    if not svc:
        return {"error": "Google not connected"}
    safe = query.replace("'", "\\'")

    def run():
        r = svc.files().list(
            q=f"name contains '{safe}' and trashed=false", pageSize=limit,
            fields="files(id,name,mimeType,modifiedTime,webViewLink)").execute()
        return r.get("files", [])
    try:
        return {"files": await asyncio.to_thread(run)}
    except Exception as e:
        return {"error": str(e)}


async def drive_get_file(file_id: str) -> dict:
    svc = await get_service("drive", "v3")
    if not svc:
        return {"error": "Google not connected"}

    def run():
        meta = svc.files().get(fileId=file_id, fields="id,name,mimeType,webViewLink").execute()
        text = ""
        if meta.get("mimeType") == "application/vnd.google-apps.document":
            text = svc.files().export(fileId=file_id, mimeType="text/plain").execute().decode("utf-8", "replace")
        return meta, text[:20000]
    try:
        meta, text = await asyncio.to_thread(run)
        return {"file": meta, "text": text}
    except Exception as e:
        return {"error": str(e)}
