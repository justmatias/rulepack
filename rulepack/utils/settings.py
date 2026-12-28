from typing import cast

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


class DeferredSettings:
    """Stands in for `RuntimeSettings` and reads it on first use.

    Reading at import would raise before a command or hook can report the error.
    """

    def __getattr__(self, name: str) -> object:
        # Python calls this only for a name the instance does not hold yet.
        try:
            settings = RuntimeSettings()
        except ValidationError as error:
            raise SettingsError(describe_validation_error(error)) from error
        vars(self).update(settings)
        return getattr(settings, name)


Settings = cast("RuntimeSettings", DeferredSettings())  # pylint: disable=invalid-name
