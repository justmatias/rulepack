import sys
from collections.abc import Generator
from contextlib import contextmanager
from time import perf_counter

from .settings import Settings

TIMING_PREFIX = "rulepack timing "


@contextmanager
def measure_phase(name: str) -> Generator[None, None, None]:
    if not Settings.RULEPACK_TIMING_ENABLED:
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        sys.stderr.write(
            f"{TIMING_PREFIX}{name} {(perf_counter() - started) * 1000:.3f}\n"
        )
