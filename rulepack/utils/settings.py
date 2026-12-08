from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    RULEPACK_TIMINGS: str = "0"


runtime_settings = RuntimeSettings()
