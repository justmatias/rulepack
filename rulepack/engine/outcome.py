from pathlib import Path

from pydantic import Field

from rulepack.utils import StrictModel


class Finding(StrictModel):
    file: str | None
    line: int = Field(description="One-based start line.")
    rule: str | None = Field(description="The ast-grep rule ID.")
    severity: str | None
    message: str | None
    column: int | None = Field(
        default=None, description="One-based start column, in Unicode code points."
    )
    end_line: int | None = Field(default=None, description="One-based end line.")
    end_column: int | None = Field(
        default=None, description="One-based exclusive end column, in code points."
    )
    note: str | None = Field(
        default=None, description="The rule author's note, flattened and capped."
    )


class EngineError(StrictModel):
    """ast-grep could not finish the scan, so its findings are not the full set."""

    messages: list[str] = Field(description="What ast-grep or rulepack reported.")


type ScanOutcome = list[Finding] | EngineError


class JsonScanResult(StrictModel):
    """The result of a JSON-mode ast-grep scan."""

    outcome: ScanOutcome = Field(description="The findings, or why the scan failed.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


class TextScanResult(StrictModel):
    """The result of a text-mode ast-grep scan."""

    ok: bool = Field(description="Whether the scan exited cleanly with no stdout.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


class RuleTestResult(StrictModel):
    """The result of running ast-grep rule tests."""

    returncode: int = Field(description="Process exit code from ast-grep test.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")


type InspectionOutcome = dict[str, str] | EngineError
