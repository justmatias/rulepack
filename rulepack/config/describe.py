from pathlib import Path

from .settings import ResolvedConfig, StrictModel


class ConfigDescription(StrictModel):
    file: str | None
    root: str
    settings: dict[str, object]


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


def _flatten_settings(
    *, model: StrictModel, root: Path, prefix: str = ""
) -> dict[str, object]:
    dumped = model.model_dump()
    settings: dict[str, object] = {}
    for name, value in model:
        key = f"{prefix}{name}"
        if isinstance(value, StrictModel):
            settings.update(
                _flatten_settings(model=value, root=root, prefix=f"{key}.")
            )
        else:
            settings[key] = display_value(dumped[name], root)
    return settings


def describe_config(config: ResolvedConfig) -> ConfigDescription:
    return ConfigDescription(
        file=str(config.file) if config.file else None,
        root=str(config.root),
        settings=_flatten_settings(model=config.values, root=config.root),
    )
