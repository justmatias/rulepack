import sys
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

TIMING_VARIABLE = "RULEPACK_TIMINGS"
TIMING_PREFIX = "rulepack timing "

_TIMINGS_ENABLED = ContextVar("timings_enabled", default=False)


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    timings: str = Field(default="0", validation_alias=TIMING_VARIABLE)


@contextmanager
def configure_timings() -> Generator[None, None, None]:
    token = _TIMINGS_ENABLED.set(RuntimeSettings().timings == "1")
    try:
        yield
    finally:
        _TIMINGS_ENABLED.reset(token)


def timings_enabled() -> bool:
    return _TIMINGS_ENABLED.get()


@contextmanager
def measure_phase(name: str) -> Generator[None, None, None]:
    if not timings_enabled():
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        sys.stderr.write(
            f"{TIMING_PREFIX}{name} {(perf_counter() - started) * 1000:.3f}\n"
        )
