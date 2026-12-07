from enum import StrEnum
from pathlib import Path

from pydantic import Field

from rulepack.config import ResolvedConfig, StrictModel
from rulepack.engine.outcome import Finding


class Mode(StrEnum):
    FULL = "full"
    CHANGED = "changed"
    FILES = "files"


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"
    JSON_DETAILS = "json-details"


class LintError(Exception):
    pass


class StepResult(StrictModel):
    ok: bool
    skipped: str | None = None
    findings: list[Finding | str] = Field(default_factory=list)


class LintRun(StrictModel):
    """What one `rulepack lint` invocation scans and how it reports."""

    config: ResolvedConfig
    mode: Mode = Mode.FULL
    files: list[Path] = Field(default_factory=list)
    staged_blobs: dict[Path, str] = Field(default_factory=dict)
    output: OutputFormat = OutputFormat.TEXT
    sarif_path: Path | None = Field(
        default=None, description="Where the scan writes its native SARIF report."
    )
    sgconfig: Path | None = Field(
        default=None,
        description="The ast-grep config to run; None when there are no checks.",
    )

    @property
    def json_output(self) -> bool:
        return self.output != OutputFormat.TEXT
