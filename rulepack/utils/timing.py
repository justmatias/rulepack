import sys
from collections.abc import Generator
from contextlib import contextmanager
from time import perf_counter

from .settings import runtime_settings

TIMING_PREFIX = "rulepack timing "


@contextmanager
def measure_phase(name: str) -> Generator[None, None, None]:
    if runtime_settings.RULEPACK_TIMING_ENABLED != "1":
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        sys.stderr.write(
            f"{TIMING_PREFIX}{name} {(perf_counter() - started) * 1000:.3f}\n"
        )
