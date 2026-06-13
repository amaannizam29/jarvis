"""Pure audio helpers (no heavy deps) so they are unit-testable in isolation."""
import io
import wave


def pcm_to_wav(pcm: bytes, sample_rate: int = 22050,
               channels: int = 1, sample_width: int = 2) -> bytes:
    """Wrap raw PCM in a valid WAV container.

    Setting channels/width/framerate here is what prevents
    'wave.Error: # channels not specified'.
    """
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()
