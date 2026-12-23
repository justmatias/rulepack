import contextlib
import sys
import time
from collections.abc import Generator

from .settings import Settings

TIMING_PREFIX = "rulepack timing "


@contextlib.contextmanager
def measure_phase(name: str) -> Generator[None, None, None]:
    if not Settings.RULEPACK_TIMING_ENABLED:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        sys.stderr.write(
            f"{TIMING_PREFIX}{name} {(time.perf_counter() - started) * 1000:.3f}\n"
        )
