import runpy
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import FakeGitHub, Report


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def report_latency(
    *,
    repository_root: Path,
    github: FakeGitHub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Callable[[int], Report]:
    """Run the reporter as the workflow does, for the given current run number."""
    script = repository_root / "scripts" / "report_latency_regressions.py"
    summary = tmp_path / "summary.md"
    monkeypatch.setattr(subprocess, "check_output", github.check_output)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    def report(current_run: int) -> Report:
        monkeypatch.setenv("GITHUB_RUN_NUMBER", str(current_run))
        runpy.run_path(str(script), run_name="__main__")
        return Report(
            summary=summary.read_text(encoding="utf-8"),
            stdout=capsys.readouterr().out,
        )

    return report
