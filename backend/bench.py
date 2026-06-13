"""Measure JarvisOS latency on YOUR hardware.
Run inside the backend container:
    docker-compose exec backend python bench.py
"""
import asyncio, time
from config import settings


async def _time(label, coro):
    start = time.perf_counter()
    ok, detail = True, ""
    try:
        detail = await coro
    except Exception as e:
        ok, detail = False, str(e)[:80]
    ms = (time.perf_counter() - start) * 1000
    print(f"{label:<30} {ms:8.0f} ms  {'OK' if ok else 'FAIL'} {str(detail)[:50]}")
    return ms


async def main():
    from clients import llm

    async def chat():
        r = await llm.chat.completions.create(
            model=settings.llm_model, max_tokens=64,
            messages=[{"role": "user", "content": "Reply with exactly: JARVIS ONLINE"}])
        return (r.choices[0].message.content or "")[:40]

    async def embed():
        r = await llm.embeddings.create(
            model=settings.embedding_model, input=["benchmark sentence"])
        return f"dim={len(r.data[0].embedding)}"

    print(f"Model: {settings.llm_model}")
    print(f"Embedding: {settings.embedding_model}")
    print("-" * 50)
    await _time("chat (1 turn)", chat())
    await _time("embedding", embed())
    print("\nRun multiple times for stable numbers.")


if __name__ == "__main__":
    asyncio.run(main())
