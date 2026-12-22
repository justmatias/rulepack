import subprocess
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from pydantic import (
    AliasPath,
    BaseModel,
    Field,
    JsonValue,
    ValidationError,
    model_validator,
)

from rulepack.utils import write_text_atomically

from .findings import accepts_scan_exit
from .outcome import EngineError, Finding, ScanOutcome

INVALID_SARIF_MESSAGE = "ast-grep wrote no valid SARIF 2.1.0 report"

EMPTY_SARIF_DOCUMENT = (
    '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
    '"results": []}]}\n'
)


class SarifLocation(BaseModel):
    uri: str | None = Field(
        default=None,
        validation_alias=AliasPath("physicalLocation", "artifactLocation", "uri"),
        description="The scanned file's percent-encoded path.",
    )
    start_line: int = Field(
        ge=1,
        validation_alias=AliasPath("physicalLocation", "region", "startLine"),
        description="The match's first line.",
    )

    @model_validator(mode="before")
    @classmethod
    def require_artifact_location_object(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        physical = data.get("physicalLocation")
        if (
            isinstance(physical, dict)
            and "artifactLocation" in physical
            and not isinstance(physical["artifactLocation"], dict)
        ):
            # Pydantic turns ValueError, not TypeError, into a ValidationError.
            raise ValueError("physicalLocation.artifactLocation must be an object")
        return data


class SarifResult(BaseModel):
    """One native ast-grep SARIF result, with the fields a finding needs."""

    rule_id: str | None = Field(
        default=None, validation_alias="ruleId", description="The rule that fired."
    )
    level: str | None = Field(default=None, description="The SARIF severity.")
    message: str | None = Field(
        default=None,
        validation_alias=AliasPath("message", "text"),
        description="The rule's message.",
    )
    locations: list[SarifLocation] = Field(
        min_length=1, description="Where the match is; the first one is used."
    )

    @model_validator(mode="before")
    @classmethod
    def require_message_object(cls, data: object) -> object:
        if isinstance(data, dict) and not isinstance(data.get("message"), dict):
            # Pydantic turns ValueError, not TypeError, into a ValidationError.
            raise ValueError(  # ruff: ignore[type-check-without-type-error]
                "message must be an object"
            )
        return data


class SarifRun(BaseModel):
    tool_name: str = Field(
        validation_alias=AliasPath("tool", "driver", "name"),
        description="The tool that wrote the report.",
    )
    results: list[dict[str, JsonValue]] = Field(
        description="The findings of one ast-grep run, as ast-grep wrote them."
    )


class SarifLog(BaseModel):
    """The parts of a native ast-grep SARIF report that decide the scan verdict."""

    version: Literal["2.1.0"] = Field(description="The SARIF version of the report.")
    runs: list[SarifRun] = Field(min_length=1, description="The tool runs.")


def write_sarif_report(path: Path, document: str) -> None:
    """Write `document` to `path` atomically, creating its folder."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomically(path=path, text=document)
    except OSError as error:
        raise OSError(f"cannot write SARIF report '{path}': {error}") from error


def parse_sarif_finding(result: dict[str, JsonValue]) -> Finding:
    """One native SARIF result, with its percent-encoded URI decoded."""
    sarif_result = SarifResult.model_validate(result)
    location = sarif_result.locations[0]
    return Finding(
        file=None if location.uri is None else unquote(location.uri),
        line=location.start_line,
        rule=sarif_result.rule_id,
        severity=sarif_result.level,
        message=sarif_result.message,
    )


def parse_sarif(completed: subprocess.CompletedProcess[str]) -> ScanOutcome:
    """The results of `ast-grep scan --format sarif`, or an error for a bad report."""
    try:
        runs = SarifLog.model_validate_json(completed.stdout).runs
        findings = [
            parse_sarif_finding(result) for run in runs for result in run.results
        ]
    except ValidationError:
        findings = None
    if findings is None or not accepts_scan_exit(
        completed.returncode, has_findings=bool(findings)
    ):
        errors = [line for line in completed.stderr.splitlines() if line.strip()]
        return EngineError(messages=[*errors, INVALID_SARIF_MESSAGE])
    return findings
