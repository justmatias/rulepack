from pathlib import Path
from typing import Any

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


def list_finding_ranges(
    findings: list[dict[str, Any]],
) -> list[tuple[str, str, int, int, int, int]]:
    """Each --json finding's rule, path and one-based range, sorted."""
    return sorted(
        (
            finding["rule"],
            Path(finding["file"]).as_posix(),
            finding["line"],
            finding["column"],
            finding["end_line"],
            finding["end_column"],
        )
        for finding in findings
    )


def write_target_files(sandbox: Path, *names: str) -> list[str]:
    """A file matching the sample-warning check for each given name."""
    for name in names:
        path = sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    return list(names)
