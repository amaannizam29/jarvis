"""LLM provider registry with automatic fallback.

Primary is NVIDIA NIM. If a call fails (rate limit, outage, auth), the router
transparently retries on the next configured provider that has a key.
All providers are OpenAI-compatible, so the same call shape works everywhere.

`llm` stays exported as the primary client for any direct callers, but new
code should use `chat_with_fallback(...)` which handles routing.
"""
from openai import AsyncOpenAI
from config import settings
from log import get_logger

logger = get_logger("clients")

# Primary — kept as `llm` for backward compatibility with existing imports.
llm = AsyncOpenAI(api_key=settings.nvidia_api_key, base_url=settings.nvidia_base_url)


def _build_providers() -> list[dict]:
    """Build provider list. Groq goes first if a key is present (fast + free).
    NVIDIA is the fallback (or primary if no Groq key). Others follow in order."""
    candidates = []

    if settings.groq_api_key:
        candidates.append({"name": "groq",
                            "client": AsyncOpenAI(api_key=settings.groq_api_key,
                                                  base_url=settings.groq_base_url),
                            "model": settings.groq_model})

    if settings.nvidia_api_key:
        candidates.append({"name": "nvidia", "client": llm, "model": settings.llm_model})

    if settings.openai_api_key:
        candidates.append({"name": "openai",
                            "client": AsyncOpenAI(api_key=settings.openai_api_key,
                                                  base_url=settings.openai_base_url),
                            "model": settings.openai_model})

    if settings.gemini_api_key:
        candidates.append({"name": "gemini",
                            "client": AsyncOpenAI(api_key=settings.gemini_api_key,
                                                  base_url=settings.gemini_openai_base_url),
                            "model": settings.gemini_chat_model})

    if not candidates:
        # nothing configured — keep nvidia as a no-key placeholder so startup doesn't crash
        candidates.append({"name": "nvidia", "client": llm, "model": settings.llm_model})

    return candidates


_PROVIDERS = _build_providers()
logger.info("LLM providers (in order): %s", [p["name"] for p in _PROVIDERS])


async def chat_with_fallback(**kwargs):
    """Call chat.completions.create, falling back across providers on failure.

    Pass everything except model/ client — those are injected per provider.
    Returns (response, provider_name). Raises only if ALL providers fail.
    """
    kwargs.pop("model", None)
    last_err = None
    for prov in _PROVIDERS:
        try:
            resp = await prov["client"].chat.completions.create(model=prov["model"], **kwargs)
            return resp, prov["name"]
        except Exception as e:
            last_err = e
            err_str = str(e)
            logger.warning("provider %s failed: %s", prov["name"], err_str[:120])
            # 403 auth errors should also fall through — the key may be invalid
            # on THIS provider but the next one might work fine
            continue
    raise RuntimeError(f"all LLM providers failed; last error: {last_err}")


def provider_names() -> list[str]:
    return [p["name"] for p in _PROVIDERS]
