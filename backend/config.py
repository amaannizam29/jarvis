"""Centralized configuration for JarvisOS — NVIDIA NIM edition.

LLM, vision, embeddings: NVIDIA NIM (OpenAI-compatible endpoint).
STT: faster-whisper (local).
TTS: Piper (local) or edge-tts (online fallback).
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- NVIDIA NIM API ---
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_api_key: str = ""                          # NVIDIA_API_KEY in .env
    llm_model: str = "meta/llama-3.1-70b-instruct"   # best tool-calling on NIM
    vision_model: str = "nvidia/llama-3.2-11b-vision-instruct"
    embedding_model: str = "BAAI/bge-small-en-v1.5"   # local fastembed, 384 dims
    embedding_dim: int = 384

    # --- Optional Gemini Live (real-time voice). Leave key blank to disable. ---
    gemini_api_key: str = ""
    gemini_live_model: str = "models/gemini-2.0-flash-live-001"
    gemini_voice: str = "Puck"
    voice_mode: str = "whisper"   # "whisper" (local) or "gemini_live" (real-time)

    # --- Multi-provider LLM fallback (all OpenAI-compatible endpoints) ---
    # Primary stays NVIDIA. Add keys to enable fallbacks; blank = skipped.
    llm_fallbacks: str = "openai,groq,gemini"   # comma list, tried in order after primary
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_openai_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_chat_model: str = "gemini-2.0-flash"

    # --- Optional ElevenLabs TTS (premium voice). Blank = use piper/edge. ---
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"   # default "Rachel"
    elevenlabs_model: str = "eleven_turbo_v2_5"

    # --- Local speech ---
    whisper_model_size: str = "base"
    tts_provider: str = "piper"
    piper_model_path: str = "/app/voices/en_GB-alan-medium.onnx"
    tts_voice: str = "en-GB-RyanNeural"

    # --- Database ---
    database_url: str = "postgresql://user:pass@localhost:5432/jarvis"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379"

    # --- n8n ---
    n8n_base_url: str = "http://localhost:5678"

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # --- Web search ---
    web_search_enabled: bool = True
    brave_api_key: str = ""   # optional: console.brave.com/search (2000 free/mo)

    # --- Google OAuth ---
    google_client_secret_file: str = "client_secret.json"
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"
    google_calendar_id: str = "primary"
    google_service_account_file: str = "service_account.json"

    # --- Secrets ---
    fernet_key: str = ""

    # --- Timezone ---
    default_timezone: str = "Europe/Berlin"
    briefing_hour: int = 7

    # --- Career OS ---
    career_location: str = "Schweinfurt"
    target_companies: str = "Bosch,Siemens,Airbus,BMW,Schaeffler,Continental"
    career_queries: str = "Praktikum Mechatronik;Werkstudent Robotik;Praktikum Embedded;internship robotics;Werkstudent Automatisierung"
    job_rss_feeds: str = ""
    job_hunter_hour: int = 8

    # --- Tunables ---
    cors_origins: str = "http://localhost:3000"
    browser_headless: bool = True
    default_user_id: int = 1
    low_resource: bool = False
    max_tool_hops: int = 5
    voice_followup_turns: int = 3


settings = Settings()
