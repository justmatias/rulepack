import subprocess
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from pydantic import BaseModel, Field, JsonValue, ValidationError

from rulepack.utils import write_text_atomically

from .findings import accepts_scan_exit
from .outcome import EngineError, Finding, ScanOutcome


class SarifWriteError(Exception):
    pass


INVALID_SARIF_MESSAGE = "ast-grep wrote no valid SARIF 2.1.0 report"

EMPTY_SARIF_DOCUMENT = (
    '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
    '"results": []}]}\n'
)


class SarifDriver(BaseModel):
    name: str = Field(description="The tool that wrote the report.")


class SarifTool(BaseModel):
    driver: SarifDriver = Field(description="The tool's main component.")


class SarifRegion(BaseModel):
    start_line: int = Field(
        ge=1, validation_alias="startLine", description="The match's first line."
    )


class SarifArtifactLocation(BaseModel):
    uri: str | None = Field(
        default=None, description="The scanned file's percent-encoded path."
    )


class SarifPhysicalLocation(BaseModel):
    artifact_location: SarifArtifactLocation = Field(
        default_factory=SarifArtifactLocation,
        validation_alias="artifactLocation",
        description="The scanned file.",
    )
    region: SarifRegion = Field(description="Where the match is in the file.")


class SarifLocation(BaseModel):
    physical_location: SarifPhysicalLocation = Field(
        validation_alias="physicalLocation", description="The match's position."
    )


class SarifMessage(BaseModel):
    text: str | None = Field(default=None, description="The rule's message.")


class SarifResult(BaseModel):
    """One native ast-grep SARIF result, with the fields a finding needs."""

    rule_id: str | None = Field(
        default=None, validation_alias="ruleId", description="The rule that fired."
    )
    level: str | None = Field(default=None, description="The SARIF severity.")
    message: SarifMessage = Field(description="What the rule reports.")
    locations: list[SarifLocation] = Field(
        min_length=1, description="Where the match is; the first one is used."
    )


class SarifRun(BaseModel):
    tool: SarifTool = Field(description="The tool that produced the run.")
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
        raise SarifWriteError(f"cannot write SARIF report '{path}': {error}") from error


def parse_sarif_finding(result: dict[str, JsonValue]) -> Finding:
    """One native SARIF result, with its percent-encoded URI decoded."""
    sarif_result = SarifResult.model_validate(result)
    location = sarif_result.locations[0].physical_location
    uri = location.artifact_location.uri
    return Finding(
        file=None if uri is None else unquote(uri),
        line=location.region.start_line,
        rule=sarif_result.rule_id,
        severity=sarif_result.level,
        message=sarif_result.message.text,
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
