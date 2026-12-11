import subprocess
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from pydantic import BaseModel, Field, JsonValue

from rulepack.utils import write_text_atomically

from .findings import INVALID_SCAN_OUTPUT_ERRORS, accepts_scan_exit
from .outcome import EngineError, Finding, ScanOutcome

INVALID_SARIF_MESSAGE = "ast-grep wrote no valid SARIF 2.1.0 report"

EMPTY_SARIF_DOCUMENT = (
    '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
    '"results": []}]}\n'
)


class SarifDriver(BaseModel):
    name: str = Field(description="The tool that wrote the report.")


class SarifTool(BaseModel):
    driver: SarifDriver = Field(description="The tool's main component.")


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
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path, document)


def parse_sarif_finding(result: dict) -> Finding:
    """One native SARIF result, with its percent-encoded URI decoded."""
    locations = result.get("locations") or [{}]
    location = locations[0].get("physicalLocation", {})
    uri = location.get("artifactLocation", {}).get("uri")
    return Finding(
        file=None if uri is None else unquote(uri),
        line=location.get("region", {}).get("startLine", 0),
        rule=result.get("ruleId"),
        severity=result.get("level"),
        message=result["message"].get("text"),
    )


def parse_sarif(completed: subprocess.CompletedProcess) -> ScanOutcome:
    """The results of `ast-grep scan --format sarif`, or an error for a bad report."""
    try:
        runs = SarifLog.model_validate_json(completed.stdout).runs
        findings = [
            parse_sarif_finding(result) for run in runs for result in run.results
        ]
    except INVALID_SCAN_OUTPUT_ERRORS:
        findings = None
    if findings is None or not accepts_scan_exit(
        completed.returncode, has_findings=bool(findings)
    ):
        errors = [line for line in completed.stderr.splitlines() if line.strip()]
        return EngineError(messages=[*errors, INVALID_SARIF_MESSAGE])
    return findings
