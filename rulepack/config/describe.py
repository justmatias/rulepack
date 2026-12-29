from typing import Self

from pydantic import Field

from rulepack.core.shared import StrictModel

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
            settings=flatten_settings(config),
        )


def flatten_settings(config: ResolvedConfig) -> dict[str, object]:
    """Each setting by dotted name, with source paths shown from the root."""
    values = config.values.model_dump(context={"root": config.root})
    return {
        "packs": values["packs"],
        "sources": values["sources"],
        **{
            f"{section}.{name}": value
            for section in ("pack_overrides", "scan")
            for name, value in values[section].items()
        },
    }
