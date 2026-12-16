from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    ModelWrapValidatorHandler,
    Tag,
    ValidationError,
    field_validator,
    model_serializer,
    model_validator,
)

Origin = Literal["default", "file", "flag"]
# Hook thresholds use this order, most severe first.
Severity = Literal["error", "warning", "info", "hint"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScanSettings(StrictModel):
    exclude: list[str] = []
    extensions: list[str] | None = None


class FixtureSettings(StrictModel):
    invalid: list[Path] = Field(
        default=[],
        description=(
            "Folders or files of code that must break the checks: every scan skips"
            " them, and the `fixtures` lint step fails if they produce no findings."
        ),
    )


class ChangedSettings(StrictModel):
    base_ref: str = "origin/main"


class SourceLintSettings(StrictModel):
    require_examples: bool = Field(
        default=False,
        description="Require a valid and an invalid example for each packed check.",
    )


class HookSettings(StrictModel):
    enabled: bool = True
    timeout: float = Field(default=10.0, gt=0, allow_inf_nan=False)
    post_edit_severity: Severity = Field(
        default="error",
        description="Minimum finding severity reported by `rulepack hook post-edit`.",
    )
    stop_severity: Severity = Field(
        default="warning",
        description="Minimum finding severity reported by `rulepack hook stop`.",
    )


class GitSource(StrictModel):
    """Packs from a git repo at a branch, tag or commit."""

    git: str
    ref: str

    @field_validator("git", "ref")
    @classmethod
    def reject_leading_dash(cls, value: str) -> str:
        if value.startswith("-"):
            raise ValueError("must not start with '-'")
        return value


class PathSource(StrictModel):
    """Packs from a local folder."""

    path: Path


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

    source: str = Field(pattern=r"^[^/]*$")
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
    disable: list[str] = []
    severity: dict[str, Severity] = {}


class ProjectConfig(StrictModel):
    packs: list[PackReference] = Field(
        default=[],
        description="The selected packs, from `sources`; `<source>/*` selects all.",
    )
    sources: dict[str, PackSource] = {}
    pack_overrides: PackOverrides = PackOverrides()
    checks_dir: Path = Field(
        default=Path("lint"),
        description=(
            "The repo's own checks: `rules/`, `rule-tests/` and an optional"
            " `sgconfig.yml`."
        ),
    )
    scan: ScanSettings = ScanSettings()
    fixtures: FixtureSettings = FixtureSettings()
    source_lint: SourceLintSettings = SourceLintSettings()
    hooks: HookSettings = HookSettings()
    changed: ChangedSettings = ChangedSettings()


class ResolvedConfig(StrictModel):
    """The merged config. Every path value is absolute."""

    root: Path
    git_root: Path | None
    file: Path | None
    lock_file: Path = Field(description="rulepack.lock, next to the config file.")
    values: ProjectConfig
    origins: dict[str, Origin] = Field(
        description="Where each setting came from, keyed by dotted setting name."
    )
