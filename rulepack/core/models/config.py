from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    Discriminator,
    Field,
    FieldSerializationInfo,
    ModelWrapValidatorHandler,
    Tag,
    ValidationError,
    field_serializer,
    field_validator,
    model_serializer,
    model_validator,
)

from rulepack.core.shared import Severity, StrictModel, format_relative_posix

CONFIG_FILE_NAME = ".rulepack.toml"
CHECKS_DIR_NAME = "lint"
LOCK_FILE_NAME = "rulepack.lock"


class ScanSettings(StrictModel):
    exclude: list[str] = Field(
        default_factory=list,
        description="Globs every scan skips, matched from the config root.",
    )


class GitSource(StrictModel):
    git: str = Field(min_length=1)
    ref: str = Field(min_length=1)

    @property
    def pinned_commit(self) -> str | None:
        return None

    @field_validator("git", "ref")
    @classmethod
    def reject_leading_dash(cls, value: str) -> str:
        if value.startswith("-"):
            raise ValueError("must not start with '-'")
        return value


class PathSource(StrictModel):
    path: Path = Field()

    @field_serializer("path")
    def serialize_path(
        self, path: Path, info: FieldSerializationInfo[dict[str, Path] | None]
    ) -> Path | str:
        if info.context and "root" in info.context:
            return format_relative_posix(
                path=self.path, root=info.context["root"], native_outside=True
            )
        return path


def classify_source(value: object) -> str:
    if isinstance(value, dict):
        return "path" if "path" in value else "git"
    return "path" if isinstance(value, PathSource) else "git"


PackSource = Annotated[
    Annotated[GitSource, Tag("git")] | Annotated[PathSource, Tag("path")],
    Discriminator(classify_source),
]


PACK_NAME_PATTERN = r"^[^/]+$"
SOURCE_NAME_PATTERN = r"^[^/]+$"
PackName = Annotated[str, Field(pattern=PACK_NAME_PATTERN)]
SourceName = Annotated[str, Field(pattern=SOURCE_NAME_PATTERN)]


class PackReference(StrictModel, frozen=True):
    source: SourceName
    name: PackName = Field()

    @classmethod
    def parse(cls, value: str) -> Self:
        source, _, name = value.partition("/")
        try:
            return cls(source=source, name=name)
        except ValidationError as error:
            raise ValueError(
                f"pack {value!r}: select packs as '<source>/<pack>'"
            ) from error

    @model_validator(mode="wrap")
    @classmethod
    def parse_qualified_name(
        cls, value: object, handler: ModelWrapValidatorHandler[Self]
    ) -> Self:
        return cls.parse(value) if isinstance(value, str) else handler(value)

    @property
    def qualified(self) -> str:
        return f"{self.source}/{self.name}"

    @model_serializer
    def serialize_qualified_name(self) -> str:
        return self.qualified


class PackOverrides(StrictModel):
    disable: list[str] = Field(default_factory=list)
    severity: dict[str, Severity] = Field(
        default_factory=dict,
    )


class ProjectConfig(StrictModel):
    packs: list[PackReference] = Field(
        default_factory=list,
    )
    sources: dict[SourceName, PackSource] = Field(default_factory=dict)
    pack_overrides: PackOverrides = Field(
        default_factory=PackOverrides,
    )
    scan: ScanSettings = Field(default_factory=ScanSettings)

    @model_validator(mode="before")
    @classmethod
    def reject_removed_source_lint(cls, data: object) -> object:
        if isinstance(data, dict) and "source_lint" in data:
            raise ValueError(
                "`[source_lint].require_examples` was removed; "
                "`packs validate` always requires examples."
            )
        return data


class ResolvedConfig(StrictModel):
    root: Path
    git_root: Path | None = Field()
    file: Path | None = Field()
    lock_file: Path
    values: ProjectConfig = Field()

    @property
    def checks_dir(self) -> Path:
        return self.root / CHECKS_DIR_NAME


class ProjectLocation(StrictModel):
    root: Path
    config_file: Path | None
    git_root: Path | None


class ConfigDescription(StrictModel):
    file: str | None
    root: str
    settings: dict[str, object]

    @classmethod
    def from_config(cls, config: ResolvedConfig) -> Self:
        return cls(
            file=str(config.file) if config.file else None,
            root=str(config.root),
            settings=flatten_settings(config),
        )


def flatten_settings(config: ResolvedConfig) -> dict[str, object]:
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
