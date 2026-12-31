from pathlib import Path

import pytest

from rulepack.core.hook.policy import filter_scan_result, list_scanning_events
from rulepack.core.models.hook import HookEvent
from rulepack.core.models.lint import (
    FindingsStepResult,
    StepFailedError,
    StepFailedFindings,
    StepPassed,
    StepSkipped,
)
from rulepack.core.shared import Severity
from tests.conftest import FindingFactory


@pytest.mark.parametrize(
    ("threshold", "visible"), [("error", 1), ("warning", 2), ("info", 3), ("hint", 4)]
)
def test_filter_keeps_findings_at_or_above_the_threshold_when_severities_are_mixed(
    *,
    threshold: Severity,
    visible: int,
    finding_factory: type[FindingFactory],
) -> None:
    findings = [
        finding_factory.build(severity=value)
        for value in ("error", "warning", "info", "hint")
    ]
    scan = StepFailedFindings(findings=findings)

    result = filter_scan_result(scan, min_severity=threshold)

    assert result == StepFailedFindings(findings=findings[:visible])


@pytest.mark.parametrize(
    "scan",
    [
        StepPassed(),
        StepSkipped(reason="no files to scan"),
        StepFailedError(messages=["error: broken rule"]),
    ],
    ids=["passed", "skipped", "error"],
)
def test_filter_keeps_a_non_finding_scan_when_it_has_no_findings(
    scan: FindingsStepResult,
) -> None:
    assert filter_scan_result(scan, min_severity="error") == scan


def test_filter_passes_the_scan_when_no_finding_meets_the_threshold(
    finding_factory: type[FindingFactory],
) -> None:
    scan = StepFailedFindings(
        findings=[finding_factory.build(severity=s) for s in ("warning", "hint")]
    )

    assert filter_scan_result(scan, min_severity="error") == StepPassed()


@pytest.mark.parametrize(
    ("config_file", "git_root", "user_rules", "events"),
    [
        (None, None, None, set()),
        (None, Path("repo"), None, set()),
        (Path(".rulepack.toml"), None, None, {"post-edit"}),
        (None, None, Path("rules"), {"post-edit"}),
        (Path(".rulepack.toml"), Path("repo"), None, {"post-edit", "stop"}),
        (None, Path("repo"), Path("rules"), {"post-edit", "stop"}),
    ],
)
def test_scanning_events_follow_the_rules_and_repository_when_listed(
    *,
    config_file: Path | None,
    git_root: Path | None,
    user_rules: Path | None,
    events: set[HookEvent],
) -> None:
    result = list_scanning_events(
        config_file=config_file, git_root=git_root, user_rules=user_rules
    )

    assert result == events
