from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

from .helpers import load_reporter


@dataclass
class ReporterRunOutput:
    stdout: str
    summary: str
    published: list[list[str]]


@pytest.fixture
def reporter_module() -> ModuleType:
    return load_reporter()


@pytest.fixture
def run_reporter(
    *,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    reporter_module: ModuleType,
) -> Callable[..., ReporterRunOutput]:
    def _run(
        *,
        runs: list[dict[str, object]],
        gh_handler: Callable[..., str],
    ) -> ReporterRunOutput:
        summary_file = tmp_path / "summary.md"
        published: list[list[str]] = []
        monkeypatch.setattr(reporter_module, "list_main_runs", lambda: runs)
        monkeypatch.setattr(reporter_module, "run_github", gh_handler)
        monkeypatch.setattr(reporter_module, "publish_regressions", published.append)
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
        monkeypatch.setenv("GITHUB_SHA", str(runs[-1]["headSha"]))
        monkeypatch.setenv("GITHUB_RUN_ID", str(runs[-1]["databaseId"]))

        reporter_module.main()

        return ReporterRunOutput(
            stdout=capsys.readouterr().out,
            summary=summary_file.read_text(encoding="utf-8"),
            published=published,
        )

    return _run
