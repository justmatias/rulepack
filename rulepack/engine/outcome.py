from pathlib import Path

from pydantic import Field

from rulepack.core.shared import Severity, StrictModel


class Finding(StrictModel):
    file: str = Field(min_length=1)
    line: int = Field(ge=1, description="One-based start line.")
    rule: str = Field(min_length=1, description="The ast-grep rule ID.")
    severity: Severity
    message: str
    column: int = Field(
        ge=1, description="One-based start column, in Unicode code points."
    )
    end_line: int = Field(ge=1, description="One-based end line.")
    end_column: int = Field(
        ge=1, description="One-based exclusive end column, in code points."
    )
    note: str | None = Field(
        default=None, description="The rule author's note, flattened and capped."
    )


class EngineError(StrictModel):
    """ast-grep could not finish the scan, so its findings are not the full set."""

    messages: list[str] = Field(description="What ast-grep or rulepack reported.")


type ScanOutcome = list[Finding] | EngineError


class JsonScanFindings(StrictModel):
    """The result of a JSON-mode ast-grep scan that finished."""

    findings: list[Finding] = Field(description="Check matches in the scanned code.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


type JsonScanResult = JsonScanFindings | EngineError


class TextScanResult(StrictModel):
    """The result of a text-mode ast-grep scan."""

    ok: bool = Field(description="Whether the scan exited cleanly with no stdout.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


type InspectionOutcome = dict[str, str] | EngineError
