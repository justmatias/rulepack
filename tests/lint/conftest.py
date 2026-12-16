from pathlib import Path

import pytest

from rulepack.engine import Finding
from tests import init_git_repository, run_git
from tests.conftest import FindingFactory


@pytest.fixture
def feature_repository(tmp_path: Path) -> Path:
    """A real git repo with a.py, b.py and notes.txt on main, checked out on feature."""
    repository = tmp_path / "feature"
    repository.mkdir()
    for name in ("a.py", "b.py", "notes.txt"):
        (repository / name).write_text("x = 1\n", encoding="utf-8")
    init_git_repository(repository)
    run_git(repository, "checkout", "--quiet", "-b", "feature")
    return repository


@pytest.fixture(params=["untracked", "changed", "staged"])
def path_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    """Commit the feature branch's files again, with no history shared with main."""
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture(params=['{"ok": true}', '{"ok": true, "findings": []}'])
def result_without_findings(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=['"oops"', '{"file": "a.py"}', "42", "null"])
def result_with_non_array_findings(request: pytest.FixtureRequest) -> str:
    return f'{{"ok": false, "findings": {request.param}}}'


@pytest.fixture
def finding_with_range_and_note(finding_factory: type[FindingFactory]) -> Finding:
    return finding_factory.build(
        column=4, end_line=12, end_column=18, note="Catch a specific exception."
    )
