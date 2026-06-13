"""Stub heavy optional dependencies so pure-logic tests can import modules
that transitively pull in asyncpg / redis / etc. Real deps are present in Docker.
"""
import sys, types

for mod in ["asyncpg", "redis", "redis.asyncio", "fastembed", "faster_whisper",
            "websockets", "feedparser", "openpyxl"]:
    if mod not in sys.modules:
        sys.modules[mod] = types.ModuleType(mod)

# minimal attributes some imports need
if not hasattr(sys.modules["fastembed"], "TextEmbedding"):
    sys.modules["fastembed"].TextEmbedding = object
