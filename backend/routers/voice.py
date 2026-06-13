"""Speech-to-text using faster-whisper, running locally. No API key, no cloud."""
import asyncio
import os
import tempfile

from fastapi import APIRouter, UploadFile, File

from config import settings

router = APIRouter()

_model = None  # loaded lazily on first request (downloads weights once)


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel(settings.whisper_model_size, device="cpu", compute_type="int8")
    return _model


async def transcribe_file(path: str) -> str:
    """Reusable: transcribe any audio file at a local path. Used by file_processor."""
    import asyncio
    def run() -> str:
        model = _get_model()
        segments, _info = model.transcribe(path)
        return " ".join(seg.text for seg in segments).strip()
    return await asyncio.to_thread(run)


@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    data = await audio.read()
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tmp:
        tmp.write(data)
        path = tmp.name

    def run() -> str:
        model = _get_model()
        segments, _info = model.transcribe(path)
        return " ".join(seg.text for seg in segments).strip()

    text = await asyncio.to_thread(run)
    os.unlink(path)
    return {"text": text}
