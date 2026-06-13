"""Optional real-time voice via Gemini Live (Multimodal Live API).

Browser streams 16 kHz PCM over a WebSocket to this proxy, which relays to
Gemini Live and streams 24 kHz PCM back. ~0.5s latency.

Model availability varies per API key and changes over time, so this proxy
queries the key's available models and auto-selects a Live-capable one
instead of hardcoding a name that may not exist for a given key.
"""
import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import settings
from log import get_logger

router = APIRouter(tags=["voice-live"])
logger = get_logger("voice_live")

SYSTEM = (
    "You are Jarvis, Sahil's personal AI assistant. Sahil is a Mechatronics "
    "Engineering student at THWS Schweinfurt building UAV and robotics projects. "
    "Be concise, direct, with dry British wit. Keep spoken replies short."
)

# Preference order if several Live models are available. First match wins.
_PREFERRED = [
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-2.5-flash-native-audio-latest",
    "gemini-live-2.5-flash-preview",
    "gemini-2.5-flash-preview-native-audio-dialog",
    "gemini-2.0-flash-live-001",
    "gemini-2.0-flash-exp",
]

_cached_model: str | None = None


async def _discover_live_model() -> str | None:
    """Ask the API which models support bidiGenerateContent for this key."""
    global _cached_model
    if _cached_model:
        return _cached_model
    try:
        import httpx
        async with httpx.AsyncClient(timeout=10) as h:
            r = await h.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": settings.gemini_api_key, "pageSize": 200},
            )
        data = r.json()
        live = []
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", []) or m.get("supportedActions", [])
            if any("bidi" in str(x).lower() for x in methods):
                name = m.get("name", "").replace("models/", "")
                if name:
                    live.append(name)
        if not live:
            logger.warning("no bidi-capable models reported for this key")
            return None
        # Pick by preference order, else first available
        for pref in _PREFERRED:
            if pref in live:
                _cached_model = pref
                break
        else:
            _cached_model = live[0]
        logger.info("Live model selected: %s (available: %s)", _cached_model, live)
        return _cached_model
    except Exception as e:
        logger.warning("model discovery failed: %s", e)
        return None


@router.get("/voice/live/status")
async def live_status():
    if not settings.gemini_api_key:
        return {"available": False, "reason": "no GEMINI_API_KEY"}
    model = await _discover_live_model()
    return {"available": bool(model), "model": model}


@router.websocket("/voice/live")
async def voice_live(ws: WebSocket):
    await ws.accept()
    if not settings.gemini_api_key:
        await ws.send_json({"type": "error", "message": "GEMINI_API_KEY not set — use whisper mode"})
        await ws.close()
        return

    try:
        import websockets
    except ImportError:
        await ws.send_json({"type": "error", "message": "websockets package missing on server"})
        await ws.close()
        return

    model = await _discover_live_model()
    if not model:
        await ws.send_json({"type": "error",
                            "message": "No Live-capable Gemini model available for this API key. "
                                       "Your key may not have Live API access."})
        await ws.close()
        return

    # v1beta endpoint (v1alpha is deprecated for this)
    url = (
        "wss://generativelanguage.googleapis.com/ws/"
        "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
        f"?key={settings.gemini_api_key}"
    )

    try:
        async with websockets.connect(url, max_size=None) as g:
            await g.send(json.dumps({
                "setup": {
                    "model": f"models/{model}",
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.gemini_voice}}
                        },
                    },
                    "systemInstruction": {"parts": [{"text": SYSTEM}]},
                    # transcribe both sides so the HUD can show text
                    "outputAudioTranscription": {},
                    "inputAudioTranscription": {},
                }
            }))
            await g.recv()  # setup ack
            await ws.send_json({"type": "ready", "model": model})

            async def client_to_gemini():
                try:
                    while True:
                        data = await ws.receive()
                        if data.get("type") == "websocket.disconnect":
                            break
                        if "text" in data and data["text"]:
                            msg = json.loads(data["text"])
                            if msg.get("audio"):
                                await g.send(json.dumps({
                                    "realtimeInput": {
                                        "mediaChunks": [{"mimeType": "audio/pcm;rate=16000", "data": msg["audio"]}]
                                    }
                                }))
                            elif msg.get("end"):
                                break
                except Exception as e:
                    logger.info("client->gemini ended: %s", e)

            async def gemini_to_client():
                try:
                    async for raw in g:
                        msg = json.loads(raw)
                        sc = msg.get("serverContent", {})
                        for part in sc.get("modelTurn", {}).get("parts", []):
                            inline = part.get("inlineData")
                            if inline and inline.get("data"):
                                await ws.send_json({"type": "audio", "data": inline["data"]})
                            if part.get("text"):
                                await ws.send_json({"type": "text", "text": part["text"]})
                        # transcriptions
                        ot = sc.get("outputTranscription", {}).get("text")
                        if ot:
                            await ws.send_json({"type": "text", "text": ot})
                        if sc.get("turnComplete"):
                            await ws.send_json({"type": "turn_complete"})
                except Exception as e:
                    logger.info("gemini->client ended: %s", e)

            await asyncio.gather(client_to_gemini(), gemini_to_client())

    except Exception as e:
        logger.exception("gemini live proxy error")
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        try:
            await ws.close()
        except Exception:
            pass
