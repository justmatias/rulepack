import subprocess

from pydantic import Field, ValidationError, field_validator

from rulepack.core.models.lint import EngineError, Finding, ScanOutcome
from rulepack.core.shared import (
    BoundaryModel,
    Severity,
    collapse_text,
    describe_validation_error,
)

from .process import describe_exit

NOTE_LIMIT = 240
INVALID_STREAM_MESSAGE = "ast-grep wrote invalid JSON stream output"


class StreamPosition(BoundaryModel):
    line: int = Field(ge=0, description="Zero-based line.")
    column: int = Field(ge=0, description="Zero-based column, in code points.")


class StreamRange(BoundaryModel):
    start: StreamPosition = Field(description="Where the match starts.")
    end: StreamPosition = Field(description="Where the match ends, exclusive.")


class StreamMatch(BoundaryModel):
    """One ast-grep `--json=stream` match, with the fields a finding needs."""

    file: str = Field(min_length=1, description="The scanned file's path.")
    rule_id: str = Field(
        min_length=1, validation_alias="ruleId", description="The rule that fired."
    )
    severity: Severity = Field(description="The rule's severity.")
    message: str = Field(description="The rule's message.")
    note: str | None = Field(default=None, description="The rule author's note.")
    range: StreamRange = Field(description="Where the match is in the file.")

    @field_validator("severity", mode="before")
    @classmethod
    def lowercase_severity(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value


def flatten_note(note: str) -> str | None:
    """A pack-authored note as one line of printable text, at most NOTE_LIMIT long."""
    return collapse_text(note)[:NOTE_LIMIT].rstrip() or None


def parse_stream_finding(line: str) -> Finding:
    """One ast-grep JSON match, with its zero-based range made one-based."""
    match = StreamMatch.model_validate_json(line)
    start, end = match.range.start, match.range.end
    return Finding(
        file=match.file,
        line=start.line + 1,
        rule=match.rule_id,
        severity=match.severity,
        message=match.message,
        column=start.column + 1,
        end_line=end.line + 1,
        end_column=end.column + 1,
        note=flatten_note(match.note) if match.note else None,
    )


def accepts_scan_exit(returncode: int, *, has_findings: bool) -> bool:
    """ast-grep exits 0 on success or 1 with error-level findings."""
    return returncode == 0 or (returncode == 1 and has_findings)


def parse_json_stream(completed: subprocess.CompletedProcess[str]) -> ScanOutcome:
    """The `--json=stream` matches, or an error for an unusable scan."""
    # Not splitlines(): JSON strings may hold U+2028 and other line breaks unescaped.
    lines = [line for line in completed.stdout.split("\n") if line.strip()]
    diagnostics = [line for line in completed.stderr.splitlines() if line.strip()]
    if not accepts_scan_exit(completed.returncode, has_findings=bool(lines)):
        return EngineError(
            messages=diagnostics
            or [describe_exit(subcommand="scan", returncode=completed.returncode)]
        )
    try:
        return [parse_stream_finding(line) for line in lines]
    except ValidationError as error:
        detail = describe_validation_error(error)
        return EngineError(
            messages=[*diagnostics, f"{INVALID_STREAM_MESSAGE}: {detail}"]
        )
