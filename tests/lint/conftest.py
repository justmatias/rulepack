from collections.abc import Callable
from pathlib import Path
from typing import Any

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


@pytest.fixture
def nested_project(feature_repository: Path, commit: Callable[..., None]) -> Path:
    """A project in a subfolder of feature_repository that scans only .py files."""
    project = feature_repository / "project"
    project.mkdir()
    (project / ".rulepack.toml").write_text(
        'scan.extensions = [".py"]\n', encoding="utf-8"
    )
    (project / "kept.py").write_text("x = 1\n", encoding="utf-8")
    commit(feature_repository)
    return project


@pytest.fixture
def _change_nested_project(nested_project: Path) -> None:
    """Add an untracked file, an index-only file and changes the scan leaves out."""
    (nested_project / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    (nested_project / "notes.txt").write_text("notes\n", encoding="utf-8")
    (nested_project.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")
    index_only = nested_project / "index_only.py"
    index_only.write_text("x = 1\n", encoding="utf-8")
    run_git(nested_project, "add", index_only.name)
    index_only.unlink()


@pytest.fixture(
    params=[
        ({}, None),
        ({"files": []}, []),
        ({"files": ["kept.py", "missing.py", "notes.txt"]}, ["kept.py"]),
        ({"changed": True, "base_ref": "HEAD"}, ["untracked.py"]),
        ({"staged": True}, ["index_only.py"]),
    ],
    ids=["full", "empty", "explicit", "changed", "staged"],
)
def scan_selection_case(
    request: pytest.FixtureRequest, nested_project: Path
) -> tuple[dict[str, Any], list[str] | None]:
    """select_scan arguments for nested_project and the file names they select."""
    arguments, expected = request.param
    if "files" in arguments:
        files = [nested_project / name for name in arguments["files"]]
        arguments = {**arguments, "files": files}
    return arguments, expected


@pytest.fixture
def project_without_git(tmp_path: Path) -> Path:
    project = tmp_path / "plain"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    return project


@pytest.fixture(params=[{"changed": True}, {"staged": True}], ids=["changed", "staged"])
def git_selection_mode(request: pytest.FixtureRequest) -> dict[str, Any]:
    """select_scan arguments for a mode that reads Git."""
    mode: dict[str, Any] = request.param
    return mode


@pytest.fixture
def _interrupt_scan_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop the scan with Ctrl+C at the moment ast-grep would start."""

    def interrupt(**_arguments: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("rulepack.engine.run._run_scan", interrupt)
