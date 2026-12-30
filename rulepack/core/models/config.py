from collections.abc import Callable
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
        description="Matched from the config root.",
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
    path: Path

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
    name: PackName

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
    git_root: Path | None
    file: Path | None
    lock_file: Path
    values: ProjectConfig

    @property
    def checks_dir(self) -> Path:
        return self.root / CHECKS_DIR_NAME


class ProjectLocation(StrictModel):
    root: Path
    config_file: Path | None
    git_root: Path | None

    @classmethod
    def find(
        cls,
        *,
        start: Path,
        is_git_root: Callable[[Path], bool],
        is_file: Callable[[Path], bool],
    ) -> Self:
        """The nearest config applies, without looking above the git root."""
        directories = (start, *start.parents)
        git_root = next((path for path in directories if is_git_root(path)), None)
        boundary = git_root or start
        candidates = (
            directory / CONFIG_FILE_NAME
            for directory in directories
            if directory.is_relative_to(boundary)
        )
        config_file = next((path for path in candidates if is_file(path)), None)
        return cls(
            root=config_file.parent if config_file else boundary,
            config_file=config_file,
            git_root=git_root,
        )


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
