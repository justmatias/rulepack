from functools import cache

from pydantic import Field, ValidationError, model_validator

from rulepack.core.shared import BoundaryModel, describe_validation_error

from .environment import read_environment


class SettingsError(ValueError):
    """A RULEPACK_* environment variable has an invalid value."""


class RuntimeSettings(BoundaryModel):
    RULEPACK_TIMING_ENABLED: bool = False
    RULEPACK_GIT_TIMEOUT: float = Field(
        default=60.0,
        gt=0,
        allow_inf_nan=False,
        description="Seconds before a network git command times out.",
    )
    RULEPACK_AST_GREP_TIMEOUT: float = Field(
        default=300.0,
        gt=0,
        allow_inf_nan=False,
        description="Seconds before an ast-grep command times out.",
    )

    @model_validator(mode="before")
    @classmethod
    def read_environment(cls, data: dict[str, object]) -> dict[str, object]:
        return {**read_environment(), **data}


@cache
def load_settings() -> RuntimeSettings:
    """Read on first use, so a command or hook can report an invalid value."""
    try:
        return RuntimeSettings()
    except ValidationError as error:
        raise SettingsError(describe_validation_error(error)) from error
