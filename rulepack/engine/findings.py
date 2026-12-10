import json
import subprocess

from .outcome import EngineError, Finding, ScanOutcome

NOTE_LIMIT = 240
INVALID_SCAN_OUTPUT_ERRORS = (AttributeError, KeyError, TypeError, ValueError)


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


def accepts_scan_exit(returncode: int, *, has_findings: bool) -> bool:
    """ast-grep exits 0 on success or 1 with error-level findings."""
    return returncode == 0 or (returncode == 1 and has_findings)


def parse_json_stream(completed: subprocess.CompletedProcess) -> ScanOutcome:
    """The `--json=stream` matches, or an error for an unusable scan."""
    # Not splitlines(): JSON strings may hold U+2028 and other line breaks unescaped.
    lines = [line for line in completed.stdout.split("\n") if line.strip()]
    diagnostics = [line for line in completed.stderr.splitlines() if line.strip()]
    if not accepts_scan_exit(completed.returncode, has_findings=bool(lines)):
        return EngineError(
            messages=diagnostics
            or [f"ast-grep scan exited with code {completed.returncode}"]
        )
    try:
        return [parse_stream_finding(line) for line in lines]
    except INVALID_SCAN_OUTPUT_ERRORS:
        return EngineError(
            messages=[*diagnostics, "ast-grep wrote invalid JSON stream output"]
        )
