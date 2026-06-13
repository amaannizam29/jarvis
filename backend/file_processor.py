"""Advanced file processing for the /ingest endpoint.

Handles: PDF, DOCX, TXT/MD/code (existing) PLUS
  - audio (mp3/wav/m4a/ogg) -> Whisper transcription
  - Excel (xlsx/xls) -> sheet/column summary + sample rows
  - CSV/TSV -> column summary + sample rows
  - archives (zip) -> file listing
  - video (mp4/mov/mkv) -> metadata + audio-track transcription if possible
  - JSON -> pretty structure
"""
import io
import json
import os
import zipfile

from log import get_logger

logger = get_logger("file_processor")

AUDIO_EXT  = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
VIDEO_EXT  = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
EXCEL_EXT  = {".xlsx", ".xls"}
ARCHIVE_EXT = {".zip"}


async def process(path: str, filename: str) -> dict:
    ext = os.path.splitext(filename)[1].lower()

    if ext in AUDIO_EXT:
        return await _transcribe_audio(path, filename)
    if ext in VIDEO_EXT:
        return await _process_video(path, filename)
    if ext in EXCEL_EXT:
        return _process_excel(path, filename)
    if ext in {".csv", ".tsv"}:
        return _process_csv(path, filename, "\t" if ext == ".tsv" else ",")
    if ext in ARCHIVE_EXT:
        return _process_zip(path, filename)
    if ext == ".json":
        return _process_json(path, filename)

    return {"unhandled": True}


async def _transcribe_audio(path: str, filename: str) -> dict:
    try:
        from routers.voice import transcribe_file  # reuse the Whisper model
        text = await transcribe_file(path)
        return {"name": filename, "type": "audio", "text": f"Transcription of {filename}:\n\n{text}"}
    except Exception as e:
        logger.warning("audio transcribe failed: %s", e)
        return {"name": filename, "type": "audio", "text": f"Could not transcribe audio: {e}"}


async def _process_video(path: str, filename: str) -> dict:
    info = []
    # Metadata via ffprobe if present
    try:
        import subprocess
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            meta = json.loads(r.stdout)
            dur = meta.get("format", {}).get("duration", "?")
            info.append(f"Duration: {dur}s")
            for st in meta.get("streams", []):
                if st.get("codec_type") == "video":
                    info.append(f"Video: {st.get('width')}x{st.get('height')} {st.get('codec_name')}")
                elif st.get("codec_type") == "audio":
                    info.append(f"Audio: {st.get('codec_name')}")
    except Exception:
        info.append("Metadata unavailable (ffprobe not installed)")

    # Try to transcribe the audio track
    transcript = ""
    try:
        import subprocess, tempfile
        wav = tempfile.mktemp(suffix=".wav")
        rr = subprocess.run(["ffmpeg", "-y", "-i", path, "-ar", "16000", "-ac", "1", wav],
                            capture_output=True, timeout=120)
        if rr.returncode == 0:
            from routers.voice import transcribe_file
            transcript = await transcribe_file(wav)
            os.remove(wav)
    except Exception as e:
        logger.info("video transcribe skipped: %s", e)

    text = f"Video {filename}:\n" + "\n".join(info)
    if transcript:
        text += f"\n\nTranscript:\n{transcript}"
    return {"name": filename, "type": "video", "text": text}


def _process_excel(path: str, filename: str) -> dict:
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = [f"Excel file {filename} — {len(wb.sheetnames)} sheet(s):"]
        for name in wb.sheetnames[:5]:
            ws = wb[name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            header = rows[0]
            out.append(f"\nSheet '{name}': {len(rows)} rows, {len(header)} cols")
            out.append("Columns: " + ", ".join(str(h) for h in header if h)[:200])
            for r in rows[1:4]:
                out.append("  " + " | ".join(str(c)[:20] for c in r))
        return {"name": filename, "type": "excel", "text": "\n".join(out)}
    except Exception as e:
        return {"name": filename, "type": "excel", "text": f"Could not read Excel: {e}"}


def _process_csv(path: str, filename: str, delim: str) -> dict:
    try:
        import csv
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f, delimiter=delim)
            rows = []
            for i, row in enumerate(reader):
                rows.append(row)
                if i >= 50:
                    break
        if not rows:
            return {"name": filename, "type": "csv", "text": "Empty file."}
        out = [f"CSV {filename}: {len(rows)}+ rows, {len(rows[0])} cols",
               "Columns: " + ", ".join(rows[0])[:300], "", "Sample:"]
        for r in rows[1:6]:
            out.append("  " + " | ".join(c[:20] for c in r))
        return {"name": filename, "type": "csv", "text": "\n".join(out)}
    except Exception as e:
        return {"name": filename, "type": "csv", "text": f"Could not read CSV: {e}"}


def _process_zip(path: str, filename: str) -> dict:
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
        out = [f"Archive {filename}: {len(names)} entries"]
        out += [f"  {n}" for n in names[:40]]
        if len(names) > 40:
            out.append(f"  ... and {len(names)-40} more")
        return {"name": filename, "type": "archive", "text": "\n".join(out)}
    except Exception as e:
        return {"name": filename, "type": "archive", "text": f"Could not read archive: {e}"}


def _process_json(path: str, filename: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        pretty = json.dumps(data, indent=2)[:3000]
        return {"name": filename, "type": "json", "text": f"JSON {filename}:\n{pretty}"}
    except Exception as e:
        return {"name": filename, "type": "json", "text": f"Could not parse JSON: {e}"}
