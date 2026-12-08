from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

TIMING_VARIABLE = "RULEPACK_TIMINGS"


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    timings: str = Field(default="0", validation_alias=TIMING_VARIABLE)


runtime_settings = RuntimeSettings()
