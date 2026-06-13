"""Async timing helper. Use:  async with atimed("label"): ...  -> logs duration in ms."""
import time
from contextlib import asynccontextmanager

from log import get_logger

logger = get_logger("perf")


@asynccontextmanager
async def atimed(label: str):
    start = time.perf_counter()
    try:
        yield
    finally:
        logger.info("%s: %.0f ms", label, (time.perf_counter() - start) * 1000)
