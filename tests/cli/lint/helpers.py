from pathlib import Path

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
