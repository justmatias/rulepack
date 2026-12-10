from collections.abc import Callable
from pathlib import Path

import pytest

from scripts import report_latency_regressions


@pytest.mark.usefixtures("_mock_confirmed_regression", "_route_job_summary")
def test_updates_one_issue_when_multiple_platforms_confirm_regressions(
    github_issue_bodies: list[str],
) -> None:
    github_issue_bodies.append("Old report")
    assert github_issue_bodies == ["Old report"]

    report_latency_regressions.main()

    (body,) = github_issue_bodies
    assert "| ubuntu-latest |" in body
    assert "| windows-latest |" in body
    assert "[200.00 ms](https://example.com/runs/1)" in body
    assert "[350.00 ms](https://example.com/runs/7) `commit-7`" in body
    assert "Optimization candidates" not in body


@pytest.mark.usefixtures("_mock_confirmed_regression", "_route_job_summary")
def test_creates_one_issue_when_the_same_confirmed_regression_is_reported_twice(
    github_issue_bodies: list[str],
) -> None:
    assert not github_issue_bodies
    report_latency_regressions.main()
    assert len(github_issue_bodies) == 1

    report_latency_regressions.main()

    assert len(github_issue_bodies) == 1


@pytest.mark.usefixtures("_route_job_summary")
def test_leaves_issues_alone_when_latency_regression_is_unconfirmed(
    *,
    install_github_mock: Callable[[tuple[int | None, ...], str], None],
    github_issue_bodies: list[str],
    unconfirmed_latency_history: tuple[int | None, ...],
) -> None:
    install_github_mock(unconfirmed_latency_history, "original")
    github_issue_bodies.append("Old report")
    assert github_issue_bodies == ["Old report"]

    report_latency_regressions.main()

    assert github_issue_bodies == ["Old report"]


@pytest.mark.usefixtures("_route_job_summary")
def test_leaves_issues_alone_when_confirmation_environment_changes(
    install_github_mock: Callable[[tuple[int | None, ...], str], None],
    github_issue_bodies: list[str],
) -> None:
    install_github_mock((200, 200, 200, 200, 200, 350, 350), "updated")
    assert not github_issue_bodies

    report_latency_regressions.main()

    assert not github_issue_bodies


@pytest.mark.usefixtures("_mock_confirmed_regression", "_route_job_summary")
def test_summarizes_optimization_candidates_when_phases_dominate_tail_latency(
    tmp_path: Path,
) -> None:
    report_latency_regressions.main()

    summary = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "Optimization candidates" in summary
    assert "| engine | 100.00 ms | 28.6% |" in summary
    assert "| config |" not in summary
    assert "| unexplained |" not in summary
