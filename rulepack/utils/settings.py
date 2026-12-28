from functools import cache

from pydantic import BaseModel, Field, ValidationError, model_validator

from .environment import read_environment
from .validation import describe_validation_error


class SettingsError(ValueError):
    """A RULEPACK_* environment variable has an invalid value."""


class RuntimeSettings(BaseModel):
    RULEPACK_TIMING_ENABLED: bool = False
    RULEPACK_GIT_TIMEOUT: float = Field(
        default=60.0,
        gt=0,
        allow_inf_nan=False,
        description="Seconds before a network git command times out.",
    )

    @model_validator(mode="before")
    @classmethod
    def read_environment(cls, data: dict[str, object]) -> dict[str, object]:
        return {**read_environment(), **data}


@cache
def load_settings() -> RuntimeSettings:
    """The process's settings, read on first use so an invalid one is catchable."""
    try:
        return RuntimeSettings()
    except ValidationError as error:
        raise SettingsError(describe_validation_error(error)) from error
