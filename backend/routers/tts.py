"""Text to speech. Default Piper (offline, British 'Jarvis' voice).
Set TTS_PROVIDER=edge for the online Microsoft voice instead.

The WAV is built by audio_util.pcm_to_wav (unit-tested) so it never raises
'wave.Error: # channels not specified'.
"""
import asyncio

from fastapi import APIRouter
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from audio_util import pcm_to_wav
from config import settings
from log import get_logger

router = APIRouter()
logger = get_logger("tts")
_voice = None


def _get_piper():
    global _voice
    if _voice is None:
        try:
            from piper import PiperVoice
        except ImportError:
            from piper.voice import PiperVoice
        logger.info("loading Piper voice: %s", settings.piper_model_path)
        _voice = PiperVoice.load(settings.piper_model_path)
    return _voice


def _pcm_from_piper(voice, text: str) -> bytes:
    """Collect raw 16-bit mono PCM, handling old and new Piper APIs."""
    pcm = bytearray()
    if hasattr(voice, "synthesize_stream_raw"):
        for chunk in voice.synthesize_stream_raw(text):
            pcm.extend(chunk)
        return bytes(pcm)
    for chunk in voice.synthesize(text):
        data = (getattr(chunk, "audio_int16_bytes", None)
                or getattr(chunk, "audio", None) or b"")
        if isinstance(data, (bytes, bytearray)):
            pcm.extend(data)
    return bytes(pcm)


class TTSRequest(BaseModel):
    text: str


@router.post("/speak")
async def speak(req: TTSRequest):
    if settings.tts_provider == "elevenlabs" and settings.elevenlabs_api_key:
        import httpx
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}/stream"
        async def stream():
            async with httpx.AsyncClient(timeout=60) as h:
                async with h.stream("POST", url,
                        headers={"xi-api-key": settings.elevenlabs_api_key,
                                 "Content-Type": "application/json"},
                        json={"text": req.text, "model_id": settings.elevenlabs_model,
                              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}) as r:
                    async for chunk in r.aiter_bytes():
                        yield chunk
        return StreamingResponse(stream(), media_type="audio/mpeg")

    if settings.tts_provider == "edge":
        import edge_tts

        async def stream():
            comm = edge_tts.Communicate(req.text, settings.tts_voice)
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        return StreamingResponse(stream(), media_type="audio/mpeg")

    def synth() -> bytes:
        voice = _get_piper()
        rate = getattr(getattr(voice, "config", None), "sample_rate", 22050)
        pcm = _pcm_from_piper(voice, req.text)
        return pcm_to_wav(pcm, sample_rate=rate, channels=1, sample_width=2)

    audio = await asyncio.to_thread(synth)
    return Response(content=audio, media_type="audio/wav")
