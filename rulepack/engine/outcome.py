from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str | None
    line: int
    rule: str | None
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


class EngineError(BaseModel):
    """ast-grep could not finish the scan, so its findings are not the full set."""

    model_config = ConfigDict(extra="forbid")

    messages: list[str] = Field(description="What ast-grep or rulepack reported.")


type ScanOutcome = list[Finding] | EngineError


class JsonScanResult(BaseModel):
    """The result of a JSON-mode ast-grep scan."""

    model_config = ConfigDict(extra="forbid")

    outcome: ScanOutcome = Field(description="The findings, or why the scan failed.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


class TextScanResult(BaseModel):
    """The result of a text-mode ast-grep scan."""

    model_config = ConfigDict(extra="forbid")

    ok: bool = Field(description="Whether the scan exited cleanly with no stdout.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")
    files: set[Path] | None = Field(
        default=None,
        description="Files at least one rule applies to; None when ast-grep cannot say.",
    )


class RuleTestResult(BaseModel):
    """The result of running ast-grep rule tests."""

    model_config = ConfigDict(extra="forbid")

    returncode: int = Field(description="Process exit code from ast-grep test.")
    stdout: str = Field(description="Raw stdout from ast-grep.")
    stderr: str = Field(description="Raw stderr from ast-grep.")


type InspectionOutcome = dict[str, str] | EngineError
