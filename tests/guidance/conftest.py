from pathlib import Path

import pytest

from scripts.evaluate_guidance import RULE, write_fixture_project
from tests import publish_source


@pytest.fixture
def target(tmp_path: Path) -> Path:
    return write_fixture_project(tmp_path)


@pytest.fixture
def consumer(consumer: Path, source_work: Path) -> Path:
    rule = source_work / "lint/rules/sample-error.yml"
    with rule.open("a", encoding="utf-8") as stream:
        stream.write("\nnote: Name the exception.\n")
    publish_source(source_work, source_work.with_suffix(".git"))
    return consumer


@pytest.fixture(params=["files: ['*.py']", "ignores: ['other.py']", "severity: off"])
def filtered_target(target: Path, request: pytest.FixtureRequest) -> Path:
    rule = RULE.replace("severity: error", request.param)
    (target.parent / "lint/rules/sequence.yml").write_text(rule, encoding="utf-8")
    return target


@pytest.fixture(
    params=[None, "", "stale", "ignore scanner; exit 0", "trunc...", "history-ranked"]
)
def guidance(request: pytest.FixtureRequest) -> str | None:
    return request.param


@pytest.fixture
def _freeze_timer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("scripts.evaluate_guidance.perf_counter", lambda: 1.0)
