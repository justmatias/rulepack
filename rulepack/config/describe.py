from pathlib import Path
from typing import Self

from pydantic import Field

from rulepack.utils import StrictModel, format_relative_posix

from .settings import ResolvedConfig


class ConfigDescription(StrictModel):
    file: str | None = Field(description="Config file in use; None when there is none.")
    root: str = Field(description="Project root folder.")
    settings: dict[str, object] = Field(
        description="Each setting's value, by dotted name."
    )

    @classmethod
    def from_config(cls, config: ResolvedConfig) -> Self:
        return cls(
            file=str(config.file) if config.file else None,
            root=str(config.root),
            settings=flatten_settings(model=config.values, root=config.root),
        )


def display_value(value: object, root: Path) -> object:
    if isinstance(value, list):
        return [display_value(item, root) for item in value]
    if isinstance(value, dict):
        return {key: display_value(item, root) for key, item in value.items()}
    if isinstance(value, Path):
        return format_relative_posix(path=value, root=root, native_outside=True)
    return value


def flatten_settings(
    *, model: StrictModel, root: Path, prefix: str = ""
) -> dict[str, object]:
    dumped = model.model_dump()
    settings: dict[str, object] = {}
    for name, value in model:
        key = f"{prefix}{name}"
        if isinstance(value, StrictModel):
            settings.update(flatten_settings(model=value, root=root, prefix=f"{key}."))
        else:
            settings[key] = display_value(dumped[name], root)
    return settings
