from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True)

    RULEPACK_TIMING_ENABLED: bool = False


runtime_settings = RuntimeSettings()
