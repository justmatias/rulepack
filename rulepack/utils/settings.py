from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    RULEPACK_TIMING_ENABLED: bool = False
    RULEPACK_GIT_TIMEOUT: float = Field(
        default=60.0,
        gt=0,
        allow_inf_nan=False,
        description="Seconds before a network git command times out.",
    )


Settings = RuntimeSettings()  # pylint: disable=invalid-name
