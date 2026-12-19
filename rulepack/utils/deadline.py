import contextlib
import math
import time
from collections.abc import Generator
from contextvars import ContextVar

_DEADLINE: ContextVar[float | None] = ContextVar("deadline", default=None)
# A private binding lets tests pin this clock without changing time.monotonic.
_monotonic = time.monotonic


@contextlib.contextmanager
def apply_deadline(deadline: float) -> Generator[None, None, None]:
    """Cap every subprocess started inside the block at a monotonic `deadline`."""
    token = _DEADLINE.set(deadline)
    try:
        yield
    finally:
        _DEADLINE.reset(token)


def limit_timeout(timeout: float | None) -> float | None:
    """`timeout`, shortened to the time left before the active deadline."""
    deadline = _DEADLINE.get()
    if deadline is None or math.isinf(deadline):
        return timeout
    remaining = max(deadline - _monotonic(), 0.0)
    return remaining if timeout is None else min(timeout, remaining)
