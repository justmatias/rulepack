from pathlib import Path
from typing import Annotated, Literal, Self, get_args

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

from rulepack.utils import StrictModel, format_relative_posix

from .project_paths import CHECKS_DIR_NAME

Severity = Literal["error", "warning", "info", "hint"]
SEVERITY_ORDER: tuple[Severity, ...] = get_args(Severity)


class ScanSettings(StrictModel):
    exclude: list[str] = Field(
        default_factory=list,
        description="Globs every scan skips, matched from the config root.",
    )


class GitSource(StrictModel):
    """Packs from a git repo at a branch, tag or commit."""

    git: str = Field(description="The repo's URL or path, as `git clone` takes it.")
    ref: str = Field(description="Branch, tag or commit.")

    @property
    def pinned_commit(self) -> str | None:
        """None: only a lock entry pins a commit."""
        return None

    @field_validator("git", "ref")
    @classmethod
    def reject_leading_dash(cls, value: str) -> str:
        if value.startswith("-"):
            raise ValueError("must not start with '-'")
        return value

    def resolve_paths(self, _base: Path) -> Self:
        """Itself: a git source has no local paths."""
        return self


class PathSource(StrictModel):
    """Packs from a local folder."""

    path: Path = Field(
        description="Source folder; relative paths start at the config root."
    )

    def resolve_paths(self, base: Path) -> Self:
        """A copy whose relative path starts from `base`."""
        return self.model_copy(update={"path": base / self.path.expanduser()})

    @field_serializer("path")
    def serialize_path(
        self, path: Path, info: FieldSerializationInfo[dict[str, Path] | None]
    ) -> Path | str:
        """Relative to the context's `root` when one is given, for display."""
        if info.context and "root" in info.context:
            return format_relative_posix(
                path=self.path, root=info.context["root"], native_outside=True
            )
        return path


def classify_source(value: object) -> str:
    """A table with `path` is a path source; any other is a git source."""
    if isinstance(value, dict):
        return "path" if "path" in value else "git"
    return "path" if isinstance(value, PathSource) else "git"


PackSource = Annotated[
    Annotated[GitSource, Tag("git")] | Annotated[PathSource, Tag("path")],
    Discriminator(classify_source),
]


PACK_NAME_PATTERN = r"^[^/]+$"
PackName = Annotated[str, Field(pattern=PACK_NAME_PATTERN)]


class PackReference(StrictModel, frozen=True):
    """A pack selected as `<source>/<pack>`."""

    source: str = Field(
        pattern=r"^[^/]*$", description="The source's name in `sources`."
    )
    name: PackName = Field(
        description="Pack name in the source's packs.toml, or `*` for all."
    )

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
    disable: list[str] = Field(
        default_factory=list, description="IDs of pack checks to skip."
    )
    severity: dict[str, Severity] = Field(
        default_factory=dict,
        description="Severity to use instead of the pack's, by check ID.",
    )


class ProjectConfig(StrictModel):
    packs: list[PackReference] = Field(
        default_factory=list,
        description="The selected packs, from `sources`; `<source>/*` selects all.",
    )
    sources: dict[str, PackSource] = Field(
        default_factory=dict, description="Where packs come from, by source name."
    )
    pack_overrides: PackOverrides = Field(
        default_factory=PackOverrides,
        description="Changes to the selected packs' checks.",
    )
    scan: ScanSettings = Field(
        default_factory=ScanSettings, description="Which files scans leave out."
    )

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
    """The merged config. Every path value is absolute."""

    root: Path = Field(description="Folder of the config, else Git root or start.")
    git_root: Path | None = Field(
        description="Git root at or above the start folder; None outside a repo."
    )
    file: Path | None = Field(
        description="Config file that was read; None when there is none."
    )
    lock_file: Path = Field(description="rulepack.lock, next to the config file.")
    values: ProjectConfig = Field(
        description="Resolved settings, or the defaults without a config file."
    )

    @property
    def checks_dir(self) -> Path:
        return self.root / CHECKS_DIR_NAME
