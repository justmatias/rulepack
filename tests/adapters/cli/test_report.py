import pytest

from rulepack.adapters.cli import build_step_report
from rulepack.core.models.lint import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
)
from tests.conftest import FindingFactory


@pytest.mark.parametrize(
    ("step", "wire"),
    [
        pytest.param(
            StepPassed(), '{"ok":true,"skipped":null,"findings":[]}', id="passed"
        ),
        pytest.param(
            StepSkipped(reason="no files to scan"),
            '{"ok":true,"skipped":"no files to scan","findings":[]}',
            id="skipped",
        ),
        pytest.param(
            StepFailedError(messages=["error: bad rule"]),
            '{"ok":false,"skipped":null,"findings":["error: bad rule"]}',
            id="error",
        ),
        pytest.param(
            StepFailedReport(),
            '{"ok":false,"skipped":null,"findings":[]}',
            id="report",
        ),
    ],
)
def test_step_report_keeps_the_wire_format_when_a_step_has_no_findings(
    step: StepResult, wire: str
) -> None:
    assert build_step_report(step).model_dump_json() == wire


def test_step_report_lists_each_finding_when_checks_match(
    finding_factory: type[FindingFactory],
) -> None:
    finding = finding_factory.build()

    report = build_step_report(StepFailedFindings(findings=[finding]))

    assert report.model_dump() == {
        "ok": False,
        "skipped": None,
        "findings": [finding.model_dump()],
    }
