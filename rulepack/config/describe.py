from pathlib import Path

from .settings import Origin, ResolvedConfig, StrictModel


class SettingDescription(StrictModel):
    value: object
    source: Origin


class ConfigDescription(StrictModel):
    file: str | None
    root: str
    settings: dict[str, SettingDescription]


def display_value(value: object, root: Path) -> object:
    if isinstance(value, list):
        return [display_value(item, root) for item in value]
    if isinstance(value, dict):
        return {key: display_value(item, root) for key, item in value.items()}
    if isinstance(value, Path):
        return (
            value.relative_to(root).as_posix()
            if value.is_relative_to(root)
            else str(value)
        )
    return value


def describe_config(config: ResolvedConfig) -> ConfigDescription:
    values = config.values.model_dump()
    settings: dict[str, SettingDescription] = {}
    for key, source in config.origins.items():
        value = values
        for name in key.split("."):
            value = value[name]
        settings[key] = SettingDescription(
            value=display_value(value, config.root), source=source
        )
    return ConfigDescription(
        file=str(config.file) if config.file else None,
        root=str(config.root),
        settings=settings,
    )
