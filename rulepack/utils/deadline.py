import contextlib
import math
import time
from collections.abc import Callable, Generator
from contextvars import ContextVar
from dataclasses import dataclass

type MonotonicClock = Callable[[], float]


@dataclass(frozen=True, slots=True)
class _Deadline:
    at: float
    clock: MonotonicClock


_ACTIVE_DEADLINE: ContextVar[_Deadline | None] = ContextVar("deadline", default=None)


@contextlib.contextmanager
def apply_deadline(
    deadline: float, *, clock: MonotonicClock = time.monotonic
) -> Generator[None, None, None]:
    """Cap every subprocess started inside the block at a monotonic `deadline`."""
    token = _ACTIVE_DEADLINE.set(_Deadline(at=deadline, clock=clock))
    try:
        yield
    finally:
        _ACTIVE_DEADLINE.reset(token)


def limit_timeout(timeout: float | None) -> float | None:
    """`timeout`, shortened to the time left before the active deadline."""
    active = _ACTIVE_DEADLINE.get()
    if active is None or math.isinf(active.at):
        return timeout
    remaining = max(active.at - active.clock(), 0.0)
    return remaining if timeout is None else min(timeout, remaining)
