from pathlib import Path
from typing import Any

from tests.cli.helpers import parse_findings

SAMPLE_WARNING_FIELDS = {
    "file": "target.py",
    "line": 1,
    "rule": "sample-warning",
    "severity": "warning",
    "message": "Sample warning check: log instead of calling print()",
    "column": 1,
    "end_line": 1,
    "end_column": 9,
    "note": None,
}


def write_target_files(sandbox: Path, *names: str) -> list[str]:
    """A file matching the sample-warning check for each given name."""
    for name in names:
        path = sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    return list(names)


def list_locations(report: dict[str, Any]) -> list[tuple[str, int]]:
    findings = parse_findings(report["scan"])
    return sorted((finding.file, finding.line) for finding in findings)
