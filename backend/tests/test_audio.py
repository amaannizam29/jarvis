"""Tests for the TTS WAV wrapper (the fix for 'wave.Error: # channels not specified').

These run without Piper, Ollama, or a network: they exercise the pure WAV builder
that every Piper response goes through. A valid PCM16 mono WAV is exactly what
browsers play from the /speak endpoint.
"""
import io
import wave

from audio_util import pcm_to_wav


def _silence(n_samples: int) -> bytes:
    return b"\x00\x00" * n_samples  # 16-bit samples


def test_pcm_to_wav_sets_required_header_fields():
    data = pcm_to_wav(_silence(2205), sample_rate=22050)
    with wave.open(io.BytesIO(data), "rb") as wf:
        assert wf.getnchannels() == 1          # the field whose absence caused the crash
        assert wf.getsampwidth() == 2          # 16-bit
        assert wf.getframerate() == 22050
        assert wf.getnframes() == 2205


def test_pcm_to_wav_is_riff_wave():
    data = pcm_to_wav(_silence(100))
    assert data[:4] == b"RIFF"
    assert data[8:12] == b"WAVE"


def test_pcm_to_wav_handles_empty_pcm():
    data = pcm_to_wav(b"", sample_rate=16000)
    with wave.open(io.BytesIO(data), "rb") as wf:
        assert wf.getnframes() == 0
        assert wf.getframerate() == 16000


def test_pcm_to_wav_respects_custom_rate():
    data = pcm_to_wav(_silence(10), sample_rate=48000)
    with wave.open(io.BytesIO(data), "rb") as wf:
        assert wf.getframerate() == 48000
