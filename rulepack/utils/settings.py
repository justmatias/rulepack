from pydantic import BaseModel, Field, model_validator

from .environment import read_environment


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


Settings = RuntimeSettings()  # pylint: disable=invalid-name
