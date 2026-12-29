import contextlib
import shutil
import subprocess
import sys
import threading
from collections.abc import Generator
from pathlib import Path
from typing import IO, Any

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack.packs import LockEntry
from rulepack.packs.sources.fetch import locate_cache_directory
from tests.helpers import run_git

from .helpers import StalledGitScripts


@register_fixture
class LockEntryFactory(ModelFactory[LockEntry]):
    ref = "main"


@pytest.fixture
def _change_to_source_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture(params=[("--source", "main"), ("repo", "-topic")], ids=["git", "ref"])
def invalid_source_lock(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    git, ref = request.param
    path = tmp_path / "rulepack.lock"
    commit = "0" * 40
    path.write_text(
        f'[sources.team]\ngit = "{git}"\nref = "{ref}"\ncommit = "{commit}"\n',
        encoding="utf-8",
    )
    return path


@pytest.fixture
def _publish_another_clone_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make a parallel run publish its clone just before this one renames."""
    replace = Path.replace

    def publish_after_another_clone(pending: Path, destination: Path) -> Path:
        winner = pending.with_name("winner")
        shutil.copytree(pending, winner)
        (winner / "winner-marker").touch()
        replace(winner, destination)
        return replace(pending, destination)

    monkeypatch.setattr(Path, "replace", publish_after_another_clone)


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
    """Run the stub in place of git and wait until its child holds the output."""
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
    """A user's repository, with a branch its `origin` does not have."""
    repository = tmp_path / "hook-repository"
    run_git(tmp_path, "clone", "--quiet", source_url, str(repository))
    run_git(repository, "branch", "local-only")
    run_git(repository, "checkout", "--quiet", "-b", "topic")
    return repository


@pytest.fixture
def _export_git_dir(hook_repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Set `GIT_DIR` as a git hook in a linked worktree does."""
    monkeypatch.setenv("GIT_DIR", str(hook_repository / ".git"))


@pytest.fixture
def aliased_source_url() -> str:
    return "rulepack-test://source"


@pytest.fixture
def _rewrite_alias_to_source(
    *, aliased_source_url: str, source_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Set the `git -c` settings that resolve the alias, through the environment."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{source_url}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", aliased_source_url)


@pytest.fixture
def credential_url() -> str:
    return "https://user:FAKE@TOKEN@example.invalid/repo.git"


@pytest.fixture
def _fail_git_naming_the_url(
    credential_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail every subprocess as git does, with the URL's userinfo on stderr."""

    def fail(
        command: list[str], *, stderr: IO[bytes], **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        url = credential_url.replace("user:FAKE@", "")
        stderr.write(f"fatal: unable to access '{url}/'".encode())
        return subprocess.CompletedProcess(command, 128)

    monkeypatch.setattr(subprocess, "run", fail)


@pytest.fixture
def _clone_for_credential_url(
    *,
    credential_url: str,
    source_url: str,
    escaping_symlink_commit: str,  # pylint: disable=unused-argument  # cloned after it
) -> None:
    """Put the source's clone in the credential URL's cache, so nothing connects."""
    clone = locate_cache_directory(credential_url) / "clone.git"
    run_git(Path.cwd(), "clone", "--quiet", "--bare", source_url, str(clone))
