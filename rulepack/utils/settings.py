import os

from pydantic import BaseModel, Field, model_validator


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
        return {**os.environ, **data}


Settings = RuntimeSettings()  # pylint: disable=invalid-name


def copy_environment_without(names: frozenset[str]) -> dict[str, str]:
    """The current environment for a child process, without the variables `names`."""
    return {name: value for name, value in os.environ.items() if name not in names}
