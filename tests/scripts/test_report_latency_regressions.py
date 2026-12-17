from collections.abc import Callable

from .helpers import PLATFORMS, FakeGitHub, Report, comparison_row


def test_marks_platforms_unavailable_when_every_download_fails(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for _ in range(3):
        github.record_run(p95=None)

    report = report_latency(3)

    for platform in PLATFORMS:
        assert (
            f"| {platform} | none | unavailable | no measurement from run #3 or later |"
        ) in report.summary
    assert "No fresh measurement to inspect." in report.summary
    assert report.stdout == (
        "::warning::Latency not compared: ubuntu-latest (unavailable), "
        "macos-latest (unavailable), windows-latest (unavailable)\n"
    )
    assert github.issue_commands == []


def test_skips_issue_when_latest_measurement_is_stale(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for p95 in [1000.0] * 5 + [2000.0] * 2 + [None]:
        github.record_run(p95=p95)

    report = report_latency(8)

    assert (
        comparison_row(
            platform="ubuntu-latest",
            latest_run=7,
            status="unavailable",
            detail="no measurement from run #8 or later",
        )
        in report.summary
    )
    assert "No fresh measurement to inspect." in report.summary
    assert "No sustained latency regression" not in report.stdout
    assert github.issue_commands == []


def test_evaluates_measured_platforms_when_one_is_missing(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for _ in range(6):
        github.record_run(p95=1000.0)
    github.record_run(p95=1000.0, platforms=("ubuntu-latest", "windows-latest"))

    report = report_latency(7)

    assert (
        comparison_row(
            platform="macos-latest",
            latest_run=6,
            status="unavailable",
            detail="no measurement from run #7 or later",
        )
        in report.summary
    )
    assert report.stdout == (
        "No sustained latency regression on ubuntu-latest, windows-latest.\n"
        "::warning::Latency not compared: macos-latest (unavailable)\n"
    )


def test_reports_insufficient_history_when_environment_changes(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for _ in range(6):
        github.record_run(p95=1000.0)
    github.record_run(p95=2000.0, environment="Linux, Python 3.14, ast-grep 0.52.0")

    report = report_latency(7)

    assert (
        comparison_row(
            platform="windows-latest",
            latest_run=7,
            status="insufficient",
            detail="environment changed since run #6",
        )
        in report.summary
    )
    assert report.stdout.startswith("::warning::Latency not compared:")
    assert github.issue_commands == []


def test_reports_insufficient_history_when_six_runs_are_comparable(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for p95 in [1000.0] * 4 + [2000.0] * 2:
        github.record_run(p95=p95)

    report = report_latency(6)

    assert (
        comparison_row(
            platform="ubuntu-latest",
            latest_run=6,
            status="insufficient",
            detail="no workload has 5 comparable baseline runs",
        )
        in report.summary
    )
    assert github.issue_commands == []


def test_reports_no_regression_when_seven_comparable_runs_are_clean(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for _ in range(7):
        github.record_run(p95=1000.0)

    report = report_latency(7)

    assert (
        comparison_row(
            platform="macos-latest",
            latest_run=7,
            status="evaluated",
            detail="compared 1 of 1 workloads",
        )
        in report.summary
    )
    assert report.stdout == (
        "No sustained latency regression on "
        "ubuntu-latest, macos-latest, windows-latest.\n"
    )
    assert github.issue_commands == []


def test_publishes_issue_when_seven_comparable_runs_regress(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for p95 in [1000.0] * 5 + [2000.0] * 2:
        github.record_run(p95=p95)
    assert github.issue_commands == []

    report = report_latency(7)

    assert report.stdout == ""
    [command] = github.issue_commands
    assert command[:4] == ["gh", "issue", "create", "--title"]
    body = command[-1]
    for platform in PLATFORMS:
        assert f"| {platform} | lint, working-tree" in body
    assert "`sha6` | [2000.00 ms](https://github.test/runs/7) `sha7` |" in body


def test_compares_newer_runs_when_report_finishes_late(
    github: FakeGitHub, report_latency: Callable[[int], Report]
) -> None:
    for p95 in [1000.0] * 5 + [2000.0] * 2:
        github.record_run(p95=p95)

    report = report_latency(6)

    assert "Fresh measurements come from run #6 or later." in report.summary
    assert len(github.issue_commands) == 1
