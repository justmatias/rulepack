import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

reporter_spec = importlib.util.spec_from_file_location(
    "latency_reporter",
    Path(__file__).resolve().parents[1] / "scripts/report_latency_regressions.py",
)
assert reporter_spec is not None and reporter_spec.loader is not None
report_latency_regressions: Any = importlib.util.module_from_spec(reporter_spec)
sys.modules[reporter_spec.name] = report_latency_regressions
reporter_spec.loader.exec_module(report_latency_regressions)


def test_main_reports_available_platforms_when_mac_artifact_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = [
        {
            "number": number,
            "databaseId": run_id,
            "url": f"https://github.com/justmatias/rulepack/actions/runs/{run_id}",
            "headSha": f"commit-{number}",
            "conclusion": "success",
            "status": "completed",
        }
        for number, run_id in ((1, 101), (2, 102))
    ]
    platform_artifacts = {
        101: report_latency_regressions.PLATFORMS,
        102: report_latency_regressions.PLATFORMS,
        103: ("ubuntu-latest", "windows-latest"),
    }

    def run_github(*arguments: str) -> str:
        if arguments[:2] == ("run", "list"):
            return json.dumps(runs)
        if arguments[0] == "api":
            run_id = int(arguments[1].split("/")[-2])
            return json.dumps({
                "artifacts": [
                    {"name": f"latency-{platform}", "expired": False}
                    for platform in platform_artifacts[run_id]
                ]
            })
        if arguments[:2] == ("run", "download"):
            run_id = int(arguments[2])
            output_directory = Path(arguments[-1])
            for platform in platform_artifacts[run_id]:
                artifact = output_directory / f"latency-{platform}"
                artifact.mkdir(parents=True, exist_ok=True)
                (artifact / "latency.jsonl").write_text(
                    "Linux, Python 3.12, ast-grep 0.51\n"
                    + json.dumps({
                        "mode": "working",
                        "source": "local",
                        "cache": "unused",
                        "files": 1,
                        "rules": 2,
                        "samples": 30,
                        "milliseconds": {"wall": {"p95": 100}},
                    })
                    + "\n",
                    encoding="utf-8",
                )
            return ""
        if arguments[:2] == ("issue", "list"):
            return "[]"
        raise AssertionError(f"Unexpected GitHub CLI call: {arguments}")

    reported_platforms = []
    report_platform = report_latency_regressions.report_platform

    def record_report_platform(
        *,
        platform: str,
        runs: tuple[
            report_latency_regressions.BenchmarkRun,
            report_latency_regressions.BenchmarkRun,
            report_latency_regressions.BenchmarkRun,
        ],
        issue_titles: set[str],
    ) -> None:
        reported_platforms.append(platform)
        report_platform(platform=platform, runs=runs, issue_titles=issue_titles)

    monkeypatch.setattr(report_latency_regressions, "run_github", run_github)
    monkeypatch.setattr(
        report_latency_regressions, "report_platform", record_report_platform
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_RUN_ID", "103")
    monkeypatch.setenv("GITHUB_RUN_NUMBER", "3")
    monkeypatch.setenv("GITHUB_SHA", "commit-3")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "justmatias/rulepack")

    report_latency_regressions.main()

    assert reported_platforms == ["ubuntu-latest", "windows-latest"]
