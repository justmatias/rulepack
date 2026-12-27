import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from rulepack.engine import Finding
from rulepack.lint.selection.changed_lines import ChangedLines
from tests.conftest import FindingFactory
from tests.helpers import init_git_repository, run_git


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


@pytest.fixture
def _change_files_with_spaces(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    """Modify, rename and add files whose names have spaces."""
    (feature_repository / "old notes.py").write_text("x = 1\n", encoding="utf-8")
    commit(feature_repository)
    (feature_repository / "old notes.py").write_text("x = 2\n", encoding="utf-8")
    run_git(feature_repository, "mv", "a.py", "new name.py")
    (feature_repository / "un tracked.py").write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def conflict_merge(
    feature_repository: Path, commit: Callable[..., None]
) -> Callable[[], str]:
    """Stop a merge on a conflict and return the conflicted file's name."""

    def merge() -> str:
        name = "two words.py"
        path = feature_repository / name
        run_git(feature_repository, "checkout", "--quiet", "-b", "other")
        path.write_text("x = 2\n", encoding="utf-8")
        commit(feature_repository)
        run_git(feature_repository, "checkout", "--quiet", "feature")
        path.write_text("x = 3\n", encoding="utf-8")
        commit(feature_repository)
        with pytest.raises(subprocess.CalledProcessError):
            run_git(feature_repository, "merge", "--quiet", "other")
        return name

    return merge


@pytest.fixture(params=["untracked", "changed"])
def path_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    """Commit the feature branch's files again, with no history shared with main."""
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture
def _branch_from_origin_develop(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    """Change b.py on origin/develop, then a.py on a feature branch from it."""
    run_git(feature_repository, "checkout", "--quiet", "-b", "develop")
    (feature_repository / "b.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)
    run_git(feature_repository, "update-ref", "refs/remotes/origin/develop", "HEAD")
    run_git(feature_repository, "checkout", "--quiet", "-B", "feature")
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)


@pytest.fixture
def nested_project(feature_repository: Path, commit: Callable[..., None]) -> Path:
    """A project in a subfolder of feature_repository."""
    project = feature_repository / "project"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "kept.py").write_text("x = 1\n", encoding="utf-8")
    commit(feature_repository)
    return project


@pytest.fixture
def _change_nested_project(nested_project: Path) -> None:
    """Add an untracked file and changes the scan leaves out."""
    (nested_project / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    (nested_project / "notes.txt").write_text("notes\n", encoding="utf-8")
    (nested_project.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")


@pytest.fixture(
    params=[
        ({}, None),
        ({"files": []}, []),
        (
            {"files": ["kept.py", "missing.py", "notes.txt"]},
            ["kept.py", "notes.txt"],
        ),
        (
            {"changed": True, "base_ref": "HEAD"},
            ["notes.txt", "untracked.py"],
        ),
    ],
    ids=["full", "empty", "explicit", "changed"],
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


@pytest.fixture
def tracked_file(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    """Commit tracked.py with three single-line assignments."""
    tracked = fresh_repository / "tracked.py"
    tracked.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    commit(fresh_repository, "tracked")
    return tracked


@pytest.fixture
def ignored_file(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    """Write scratch/notes.py under a committed `.gitignore` entry for scratch/."""
    (fresh_repository / ".gitignore").write_text("scratch/\n", encoding="utf-8")
    commit(fresh_repository, "ignore scratch")
    ignored = fresh_repository / "scratch" / "notes.py"
    ignored.parent.mkdir()
    ignored.write_text("x = 1\n", encoding="utf-8")
    return ignored


@pytest.fixture
def changed_lines() -> ChangedLines:
    return ChangedLines(
        untracked={"new.py"},
        ranges={"edited.py": [(10, 12)]},
    )


@pytest.fixture(
    params=[
        {"file": "new.py", "line": 5},
        {"file": "edited.py", "line": 9, "end_line": 10},
    ],
    ids=["untracked", "overlapping"],
)
def attributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)


@pytest.fixture(
    params=[
        {"file": "edited.py", "line": 1, "end_line": 5},
        {"file": "other.py", "line": 1},
    ],
    ids=["untouched-lines", "unchanged-file"],
)
def unattributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)


@pytest.fixture(
    params=[0, 1, 2, 3],
    ids=["diff", "ls-files", "later-diff", "later-ls-files"],
)
def _fail_git_command(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Make the n-th git call, counted from zero, exit with status 1."""
    succeeded = [subprocess.CompletedProcess(["git"], 0, b"", b"")] * request.param
    calls = iter([*succeeded, subprocess.CompletedProcess(["git"], 1, b"", b"err")])

    def return_next_result(
        *_args: object, **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        return next(calls)

    monkeypatch.setattr(subprocess, "run", return_next_result)


@pytest.fixture
def git_process() -> Mock:
    """A git whose first call succeeds and whose second one times out."""
    return Mock(
        side_effect=[
            subprocess.CompletedProcess(["git"], 0, b"", b""),
            subprocess.TimeoutExpired(["git"], 0),
        ]
    )


@pytest.fixture
def _stub_git_process(monkeypatch: pytest.MonkeyPatch, git_process: Mock) -> None:
    monkeypatch.setattr(subprocess, "run", git_process)


@pytest.fixture
def ticking_clock() -> Callable[[], float]:
    """A monotonic clock that reads 100 seconds, then 101."""
    return iter((100.0, 101.0)).__next__


@pytest.fixture
def _time_out_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every git call exceed its timeout."""

    def raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(["git"], 0.1)

    monkeypatch.setattr(subprocess, "run", raise_timeout)


@pytest.fixture
def _shrink_argv_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fit one short path in each git command."""
    monkeypatch.setattr("rulepack.utils.argv.ARGV_CHAR_BUDGET", 20)


@pytest.fixture
def git_process_past_its_deadline() -> Mock:
    """A git that succeeds until it is started with no time left."""

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        if kwargs["timeout"] == 0:
            raise subprocess.TimeoutExpired(command, 0)
        return subprocess.CompletedProcess(command, 0, b"", b"")

    return Mock(side_effect=run)


@pytest.fixture
def _stub_git_process_past_its_deadline(
    monkeypatch: pytest.MonkeyPatch, git_process_past_its_deadline: Mock
) -> None:
    monkeypatch.setattr(subprocess, "run", git_process_past_its_deadline)
