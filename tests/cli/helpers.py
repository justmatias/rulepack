import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from rulepack.adapters.cli import StepReport
from rulepack.core.models.lint import Finding

type RunCommand = Callable[..., subprocess.CompletedProcess[str]]
type RunScan = Callable[..., tuple[int, dict[str, Any]]]


def write_broken_rule(repository: Path) -> None:
    """Add a rule file that ast-grep cannot parse to the repo's checks."""
    (repository / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


def parse_findings(step: object) -> list[Finding]:
    """The findings of a step's `--json` form that lists no diagnostics."""
    report = StepReport.model_validate(step)
    return TypeAdapter(list[Finding]).validate_python(report.findings)


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr
