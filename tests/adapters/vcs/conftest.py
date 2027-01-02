import contextlib
import shutil
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Generator
from os import devnull
from pathlib import Path
from typing import IO, Any
from unittest.mock import Mock

import pytest

from rulepack.adapters.runtime import load_settings
from rulepack.adapters.vcs import GitSourceVcs, GitWorkspaceVcs
from rulepack.core.models.lint import ChangedSelection, EmptySelection
from rulepack.core.ports import SourceVcs, WorkspaceVcs
from tests.helpers.integration import (
    copy_git_template,
    init_git_repository,
    read_head_commit,
    redirect_git_url,
    run_git,
)

from .helpers import StalledGitScripts


@pytest.fixture
def add_index_symlink() -> Callable[[Path, tuple[str, str]], None]:
    def add(repository: Path, symlink: tuple[str, str]) -> None:
        name, content = symlink
        # Written to the index directly, so no OS symlink privilege is needed.
        source = repository / name
        source.write_text(content, encoding="utf-8")
        blob = run_git(repository, "hash-object", "-w", name).strip()
        source.unlink()
        run_git(
            repository, "update-index", "--add", "--cacheinfo", f"120000,{blob},{name}"
        )

    return add


@pytest.fixture
def workspace_vcs() -> WorkspaceVcs:
    return GitWorkspaceVcs()


@pytest.fixture
def escaping_symlink_commit(
    *,
    add_index_symlink: Callable[[Path, tuple[str, str]], None],
    source_url: str,  # pylint: disable=unused-argument  # the source is published first
    source_work: Path,
) -> str:
    add_index_symlink(source_work, ("escape", "../outside"))
    run_git(source_work, "commit", "--quiet", "-m", "add an escaping symlink")
    run_git(source_work, "push", "--quiet", "origin", "main")
    return read_head_commit(source_work)


@pytest.fixture(scope="session")
def feature_repository_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    repository = tmp_path_factory.mktemp("feature-template") / "repository"
    repository.mkdir()
    for name in ("a.py", "b.py", "notes.txt"):
        (repository / name).write_text("x = 1\n", encoding="utf-8")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        init_git_repository(repository)
        run_git(repository, "checkout", "--quiet", "-b", "feature")
        return repository


@pytest.fixture
def feature_repository(tmp_path: Path, feature_repository_template: Path) -> Path:
    return copy_git_template(
        template=feature_repository_template, destination=tmp_path / "feature"
    )


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture
def _branch_from_origin_develop(
    feature_repository: Path, commit: Callable[..., None]
) -> None:
    run_git(feature_repository, "checkout", "--quiet", "-b", "develop")
    (feature_repository / "b.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)
    run_git(feature_repository, "update-ref", "refs/remotes/origin/develop", "HEAD")
    run_git(feature_repository, "checkout", "--quiet", "-B", "feature")
    (feature_repository / "a.py").write_text("x = 2\n", encoding="utf-8")
    commit(feature_repository)


@pytest.fixture
def tracked_file(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    tracked = fresh_repository / "tracked.py"
    tracked.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    commit(fresh_repository, "tracked")
    return tracked


@pytest.fixture
def _shrink_argv_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rulepack.adapters.runtime.argv.ARGV_CHAR_BUDGET", 20)


@pytest.fixture
def instant_git_process() -> Mock:
    return Mock(return_value=subprocess.CompletedProcess(["git"], 0, b"", b""))


@pytest.fixture
def _stub_instant_git_process(
    monkeypatch: pytest.MonkeyPatch, instant_git_process: Mock
) -> None:
    monkeypatch.setattr(subprocess, "run", instant_git_process)


@pytest.fixture
def _change_to_source_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def _publish_another_clone_first(monkeypatch: pytest.MonkeyPatch) -> None:
    replace = Path.replace

    def publish_after_another_clone(pending: Path, destination: Path) -> Path:
        winner = pending.with_name("winner")
        shutil.copytree(pending, winner)
        (winner / "winner-marker").touch()
        replace(winner, destination)
        return replace(pending, destination)

    monkeypatch.setattr(Path, "replace", publish_after_another_clone)


@pytest.fixture
def fetch_lock_holder(
    *, source_url: str, cache_directory: Path, source_vcs: SourceVcs
) -> Generator[sqlite3.Connection, None, None]:
    source_vcs.read_refs(source_url)
    [clone] = cache_directory.glob("*/clone.git")
    with contextlib.closing(
        sqlite3.connect(clone.parent / GitSourceVcs.LOCK_NAME)
    ) as holder:
        holder.execute("BEGIN IMMEDIATE")
        yield holder


@pytest.fixture
def lock_attempt_event(
    fetch_lock_holder: sqlite3.Connection,  # pylint: disable=unused-argument  # installed after
    monkeypatch: pytest.MonkeyPatch,
) -> threading.Event:
    real_connect = sqlite3.connect
    attempted = threading.Event()

    def connect_with_signal(database: Any, **kwargs: Any) -> sqlite3.Connection:
        attempted.set()
        return real_connect(database, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect_with_signal)
    return attempted


@pytest.fixture
def stalled_git_scripts(tmp_path: Path) -> StalledGitScripts:
    return StalledGitScripts(
        stub=tmp_path / "git_with_child.py",
        child=tmp_path / "holding_child.py",
        child_ready=tmp_path / "child-ready.txt",
        stub_finished=tmp_path / "stub-finished.txt",
    )


@pytest.fixture
def _write_stalled_git_scripts(stalled_git_scripts: StalledGitScripts) -> None:
    scripts = stalled_git_scripts
    scripts.child.write_text(
        "import os, pathlib, sys, threading\n"
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8')\n"
        "threading.Event().wait(30)\n",
        encoding="utf-8",
    )
    scripts.stub.write_text(
        "import pathlib, subprocess, sys, threading\n"
        f"subprocess.Popen([sys.executable, {str(scripts.child)!r}, "
        f"{str(scripts.child_ready)!r}])\n"
        "threading.Event().wait(30)\n"
        f"pathlib.Path({str(scripts.stub_finished)!r})"
        ".write_text('done', encoding='utf-8')\n",
        encoding="utf-8",
    )


@pytest.fixture
def _run_git_through_stalled_stub(
    *,
    stalled_git_scripts: StalledGitScripts,
    _write_stalled_git_scripts: None,  # the stub exists before Popen runs it
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_popen = subprocess.Popen
    child_ready = stalled_git_scripts.child_ready

    @contextlib.contextmanager
    def popen_with_stub(
        command: list[str], **kwargs: Any
    ) -> Generator[subprocess.Popen[bytes], None, None]:
        stub = str(stalled_git_scripts.stub)
        with real_popen([sys.executable, stub, *command[1:]], **kwargs) as process:
            waiter = threading.Event()
            for _ in range(200):
                if child_ready.is_file() and child_ready.read_text(encoding="utf-8"):
                    break
                waiter.wait(0.05)
            yield process

    monkeypatch.setattr(subprocess, "Popen", popen_with_stub)


@pytest.fixture
def hook_repository(tmp_path: Path, source_url: str) -> Path:
    repository = tmp_path / "hook-repository"
    run_git(tmp_path, "clone", "--quiet", source_url, str(repository))
    run_git(repository, "branch", "local-only")
    run_git(repository, "checkout", "--quiet", "-b", "topic")
    return repository


@pytest.fixture
def _export_git_dir(hook_repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_DIR", str(hook_repository / ".git"))


@pytest.fixture
def rewrite_url_to_source(
    source_url: str, monkeypatch: pytest.MonkeyPatch
) -> Callable[[str], None]:
    def rewrite(url: str) -> None:
        redirect_git_url(monkeypatch=monkeypatch, url=source_url, replacement=url)

    return rewrite


@pytest.fixture
def aliased_source_url() -> str:
    return "rulepack-test://source"


@pytest.fixture
def _rewrite_alias_to_source(
    aliased_source_url: str, rewrite_url_to_source: Callable[[str], None]
) -> None:
    rewrite_url_to_source(aliased_source_url)


@pytest.fixture
def credential_url() -> str:
    return "https://user:FAKE@TOKEN@example.invalid/repo.git"


@pytest.fixture
def _fail_git_naming_the_url(
    credential_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(
        command: list[str], *, stderr: IO[bytes], **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        url = credential_url.replace("user:FAKE@", "")
        stderr.write(f"fatal: unable to access '{url}/'".encode())
        return subprocess.CompletedProcess(command, 128)

    monkeypatch.setattr(subprocess, "run", fail)


@pytest.fixture
def _rewrite_credential_url_to_source(
    credential_url: str, rewrite_url_to_source: Callable[[str], None]
) -> None:
    rewrite_url_to_source(credential_url)


@pytest.fixture
def nested_project(fresh_repository: Path, commit: Callable[..., None]) -> Path:
    project = fresh_repository / "svc"
    project.mkdir()
    for name in ("edited.py", "old_name.py", "removed.py"):
        (project / name).write_text("a = 1\nb = 2\nc = 3\nd = 4\n", encoding="utf-8")
    commit(fresh_repository)
    for name in ("edited.py", "staged.py", "untracked.py", "../outside.py"):
        (project / name).write_text("x = 1\n", encoding="utf-8")
    run_git(project, "add", "staged.py")
    run_git(project, "mv", "old_name.py", "renamed.py")
    (project / "removed.py").unlink()
    return project


@pytest.fixture(params=[None, "HEAD~1"], ids=["staged", "committed"])
def list_after_type_change(
    *,
    request: pytest.FixtureRequest,
    fresh_repository: Path,
    commit: Callable[..., None],
    workspace_vcs: WorkspaceVcs,
) -> Callable[[], EmptySelection | ChangedSelection]:
    def list_changes() -> EmptySelection | ChangedSelection:
        if request.param:
            commit(fresh_repository)
        else:
            run_git(fresh_repository, "add", "--all")
        return workspace_vcs.list_changed_files(
            root=fresh_repository, base_ref=request.param
        )

    return list_changes


@pytest.fixture
def tracked_symlink(
    fresh_repository: Path,
    add_index_symlink: Callable[[Path, tuple[str, str]], None],
) -> Path:
    run_git(fresh_repository, "config", "core.symlinks", "true")
    link = fresh_repository / "link.py"
    add_index_symlink(fresh_repository, (link.name, "other.py"))
    run_git(fresh_repository, "commit", "--quiet", "-m", "track symlink")
    return link


@pytest.fixture
def _delete_committed_blob(fresh_repository: Path, tracked_file: Path) -> None:
    blob = run_git(fresh_repository, "rev-parse", f"HEAD:{tracked_file.name}").strip()
    blob_file = fresh_repository / ".git" / "objects" / blob[:2] / blob[2:]
    blob_file.chmod(0o644)
    blob_file.unlink()


@pytest.fixture
def many_long_names(fresh_repository: Path) -> list[str]:
    """500 untracked files whose names together exceed one Windows command line."""
    names = [f"many_{index:03d}_{'a' * 70}.py" for index in range(500)]
    for name in names:
        (fresh_repository / name).write_text("x = 1\n", encoding="utf-8")
    return names


@pytest.fixture
def shorten_git_timeout(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    def shorten() -> None:
        monkeypatch.setattr(load_settings(), "RULEPACK_GIT_TIMEOUT", 0.05)

    return shorten


@pytest.fixture
def _shorten_git_timeout(shorten_git_timeout: Callable[[], None]) -> None:
    shorten_git_timeout()


@pytest.fixture
def install_stalled_git(
    monkeypatch: pytest.MonkeyPatch,
    shorten_git_timeout: Callable[[], None],
) -> Callable[[], list[float]]:
    def install() -> list[float]:
        timeouts: list[float] = []
        real_run = subprocess.run

        def run_with_fake(
            command: list[str], *args: Any, check: bool = False, **kwargs: Any
        ) -> subprocess.CompletedProcess[bytes]:
            timeout = kwargs.get("timeout")
            if command[:1] == ["git"] and isinstance(timeout, float):
                timeouts.append(timeout)
                raise subprocess.TimeoutExpired(command, timeout)
            return real_run(command, *args, check=check, **kwargs)

        monkeypatch.setattr(subprocess, "run", run_with_fake)
        shorten_git_timeout()
        return timeouts

    return install
