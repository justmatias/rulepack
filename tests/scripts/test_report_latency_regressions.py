import subprocess
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from .conftest import ReporterRunOutput
from .helpers import make_measurement, make_run, write_artifact


def test_reports_unavailable_when_all_downloads_fail(
    reporter_module: ModuleType,
    run_reporter: Callable[..., ReporterRunOutput],
) -> None:
    runs = [make_run(1), make_run(2)]

    def fail_download(*arguments: str) -> str:
        raise subprocess.CalledProcessError(1, ["gh", *arguments])

    result = run_reporter(runs=runs, gh_handler=fail_download)

    assert not result.published
    assert "No sustained latency regression." not in result.stdout
    assert "No fresh latency comparison could be evaluated" in result.stdout
    assert "Artifact download failed for runs:" in result.summary
    assert "No latency measurements were available to inspect." in result.summary
    for platform in reporter_module.PLATFORMS:
        assert f"| {platform} | unavailable |" in result.summary


def test_skips_publication_when_latest_measurements_are_stale(
    run_reporter: Callable[..., ReporterRunOutput],
) -> None:
    runs = [make_run(i) for i in range(1, 9)]

    def fake_gh(*arguments: str) -> str:
        run_id = int(arguments[2])
        dest = Path(arguments[arguments.index("-D") + 1])
        if run_id == runs[-1]["databaseId"]:
            raise subprocess.CalledProcessError(1, ["gh", *arguments])
        threshold_id = runs[-3]["databaseId"]
        assert isinstance(threshold_id, int)
        p95 = 400.0 if run_id >= threshold_id else 100.0
        write_artifact(directory=dest, platform="ubuntu-latest", p95=p95)
        return ""

    result = run_reporter(runs=runs, gh_handler=fake_gh)

    assert not result.published
    assert "No fresh latency comparison could be evaluated" in result.stdout
    assert "| ubuntu-latest | stale |" in result.summary
    assert "| macos-latest | unavailable |" in result.summary
    assert "| windows-latest | unavailable |" in result.summary


def test_evaluates_fresh_platform_when_other_platforms_are_missing(
    run_reporter: Callable[..., ReporterRunOutput],
) -> None:
    runs = [make_run(i) for i in range(1, 8)]

    def fake_gh(*arguments: str) -> str:
        run_id = int(arguments[2])
        dest = Path(arguments[arguments.index("-D") + 1])
        write_artifact(directory=dest, platform="ubuntu-latest", p95=100.0)
        latest_id = runs[-1]["databaseId"]
        assert isinstance(latest_id, int)
        if run_id < latest_id:
            write_artifact(directory=dest, platform="windows-latest", p95=100.0)
        return ""

    result = run_reporter(runs=runs, gh_handler=fake_gh)

    assert not result.published
    assert (
        "No sustained latency regression in evaluated platforms (ubuntu-latest)"
        in result.stdout
    )
    assert "macos-latest (unavailable)" in result.stdout
    assert "windows-latest (stale)" in result.stdout
    assert "| ubuntu-latest | clean |" in result.summary
    assert "| windows-latest | stale |" in result.summary
    assert "| macos-latest | unavailable |" in result.summary


def test_marks_incomparable_when_environment_changes(
    reporter_module: ModuleType,
) -> None:
    series = [make_measurement(number=i, p95=100.0) for i in range(1, 7)]
    series.append(
        make_measurement(
            number=7,
            p95=500.0,
            environment="Linux-6.11, Python 3.12.1, ast-grep 0.31.0",
        )
    )
    latest_run = series[-1]["run"]
    assert isinstance(latest_run, dict)

    evaluation = reporter_module.evaluate_platform(
        platform="ubuntu-latest",
        series=series,
        target_run_id=latest_run["databaseId"],
    )

    assert evaluation["status"] == "incomparable"
    assert not evaluation["rows"]


def test_requires_seven_samples_when_comparing_six_vs_seven_runs(
    reporter_module: ModuleType,
) -> None:
    six_samples = [make_measurement(number=i, p95=100.0) for i in range(1, 7)]
    six_latest = six_samples[-1]["run"]
    assert isinstance(six_latest, dict)
    six_eval = reporter_module.evaluate_platform(
        platform="ubuntu-latest",
        series=six_samples,
        target_run_id=six_latest["databaseId"],
    )
    assert six_eval["status"] == "insufficient"
    assert not six_eval["rows"]

    seven_clean = [make_measurement(number=i, p95=100.0) for i in range(1, 8)]
    seven_latest = seven_clean[-1]["run"]
    assert isinstance(seven_latest, dict)
    clean_eval = reporter_module.evaluate_platform(
        platform="ubuntu-latest",
        series=seven_clean,
        target_run_id=seven_latest["databaseId"],
    )
    assert clean_eval["status"] == "clean"
    assert clean_eval["evaluated_workloads"] == 1
    assert not clean_eval["rows"]


def test_publishes_issue_when_sustained_regression_is_confirmed(
    reporter_module: ModuleType,
    run_reporter: Callable[..., ReporterRunOutput],
) -> None:
    runs = [make_run(i) for i in range(1, 8)]

    def fake_gh(*arguments: str) -> str:
        run_id = int(arguments[2])
        dest = Path(arguments[arguments.index("-D") + 1])
        threshold_id = runs[-2]["databaseId"]
        assert isinstance(threshold_id, int)
        p95 = 350.0 if run_id >= threshold_id else 100.0
        for platform in reporter_module.PLATFORMS:
            write_artifact(directory=dest, platform=platform, p95=p95)
        return ""

    result = run_reporter(runs=runs, gh_handler=fake_gh)

    assert len(result.published) == 1
    assert len(result.published[0]) == 3
    assert "Confirmed 3 sustained latency regression(s)." in result.stdout
    for platform in reporter_module.PLATFORMS:
        assert f"| {platform} | regression |" in result.summary
