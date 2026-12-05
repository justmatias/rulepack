from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag

Source = Literal["default", "file", "flag"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScanSettings(StrictModel):
    exclude: list[str] = []
    extensions: list[str] | None = None


class FixtureSettings(StrictModel):
    # Folders or files of code that must break the checks: every scan skips them,
    # and the `fixtures` lint step fails if they produce no findings.
    invalid: list[Path] = []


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


class GitSource(StrictModel):
    """Packs from a git repo at a branch, tag or commit."""

    git: str
    ref: str


class PathSource(StrictModel):
    """Packs from a local folder."""

    path: Path


def classify_source(value: Any) -> str:
    """A table with `path` is a path source; any other is a git source."""
    if isinstance(value, dict):
        return "path" if "path" in value else "git"
    return "path" if isinstance(value, PathSource) else "git"


PackSource = Annotated[
    Annotated[GitSource, Tag("git")] | Annotated[PathSource, Tag("path")],
    Discriminator(classify_source),
]


class PackOverrides(StrictModel):
    disable: list[str] = []
    severity: dict[str, Literal["error", "warning", "info", "hint"]] = {}


class ProjectConfig(StrictModel):
    # `<source>/<pack>` names, from `sources`.
    packs: list[str] = []
    sources: dict[str, PackSource] = {}
    pack_overrides: PackOverrides = PackOverrides()
    # The repo's own checks: `rules/`, `rule-tests/` and an optional `sgconfig.yml`.
    checks_dir: Path = Path("lint")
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
    # rulepack.lock, next to the config file.
    lock_file: Path
    values: ProjectConfig
    sources: dict[str, Source]
