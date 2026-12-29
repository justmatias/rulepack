import contextlib
import sys
import time
from collections.abc import Generator

from .settings import load_settings

TIMING_PREFIX = "rulepack timing "


@contextlib.contextmanager
def measure_phase(name: str) -> Generator[None, None, None]:
    settings = load_settings()
    if not settings.RULEPACK_TIMING_ENABLED:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        sys.stderr.write(
            f"{TIMING_PREFIX}{name} {(time.perf_counter() - started) * 1000:.3f}\n"
        )
