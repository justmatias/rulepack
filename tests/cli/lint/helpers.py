from pathlib import Path
from urllib.parse import unquote

from rulepack.engine import SarifLog

SAMPLE_WARNING_FIELDS = {
    "file": "target.py",
    "line": 1,
    "rule": "sample-warning",
    "severity": "warning",
    "message": "Sample warning check: log instead of calling print()",
}


def read_sarif_results(path: Path) -> list[dict]:
    log = SarifLog.model_validate_json(path.read_text(encoding="utf-8"))
    return [result for run in log.runs for result in run.results]


def list_sarif_uris(results: list[dict]) -> list[str]:
    return [
        result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for result in results
    ]


def list_sarif_ranges(results: list[dict]) -> list[tuple]:
    """Each result's rule, decoded path and one-based range, sorted."""
    ranges = []
    for result in results:
        location = result["locations"][0]["physicalLocation"]
        region = location["region"]
        ranges.append((
            result["ruleId"],
            unquote(location["artifactLocation"]["uri"]),
            region["startLine"],
            region["startColumn"],
            region["endLine"],
            region["endColumn"],
        ))
    return sorted(ranges)


def list_finding_ranges(findings: list[dict]) -> list[tuple]:
    """Each --json-details finding's rule, path and one-based range, sorted."""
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
