import json
import subprocess
from urllib.parse import unquote

from pydantic import ValidationError

from .outcome import EngineError, Finding, ScanOutcome
from .run import collect_output_lines
from .sarif import SarifLog

NOTE_LIMIT = 240
INVALID_SARIF_MESSAGE = "ast-grep wrote no valid SARIF 2.1.0 report"


def flatten_note(note: str) -> str | None:
    """A pack-authored note as one line of printable text, at most NOTE_LIMIT long."""
    printable = "".join(char if char.isprintable() else " " for char in note)
    return " ".join(printable.split())[:NOTE_LIMIT].rstrip() or None


def parse_stream_finding(line: str) -> Finding:
    """One ast-grep JSON match, with its zero-based range made one-based."""
    match = json.loads(line)
    start, end = match["range"]["start"], match["range"]["end"]
    note = match.get("note")
    return Finding(
        file=match.get("file"),
        line=start["line"] + 1,
        rule=match.get("ruleId"),
        severity=match.get("severity"),
        message=match.get("message"),
        column=start["column"] + 1,
        end_line=end["line"] + 1,
        end_column=end["column"] + 1,
        note=flatten_note(note) if note else None,
    )


def parse_json_stream(completed: subprocess.CompletedProcess) -> ScanOutcome:
    """The `--json=stream` matches; a failed run that found none is an error."""
    # Not splitlines(): JSON strings may hold U+2028 and other line breaks unescaped.
    findings = [
        parse_stream_finding(line)
        for line in completed.stdout.split("\n")
        if line.strip()
    ]
    if completed.returncode and not findings:
        return EngineError(messages=collect_output_lines(completed))
    return findings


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
        message=result.get("message", {}).get("text"),
    )


def parse_sarif(completed: subprocess.CompletedProcess) -> ScanOutcome:
    """The results of `ast-grep scan --format sarif`, or an error for a bad report."""
    try:
        runs = SarifLog.model_validate_json(completed.stdout).runs
    except ValidationError:
        runs = None
    findings = [
        parse_sarif_finding(result) for run in runs or [] for result in run.results
    ]
    # ast-grep exits 1 with results for error-level findings. Any other nonzero exit,
    # exit 1 without results, or a report that is not SARIF is an engine error.
    reported_findings_only = completed.returncode == 0 or (
        completed.returncode == 1 and bool(findings)
    )
    if runs is None or not reported_findings_only:
        errors = [line for line in completed.stderr.splitlines() if line.strip()]
        return EngineError(messages=[*errors, INVALID_SARIF_MESSAGE])
    return findings
