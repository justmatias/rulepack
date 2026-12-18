import json
import logging
import shutil
import subprocess
import sys
from collections.abc import Callable
from os import devnull
from pathlib import Path
from typing import Any

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack import cli
from rulepack.engine import Finding
from tests.packs import UnbuildablePack

from .helpers import (
    SAMPLE_REPOSITORY,
    find_git_maintenance_locks_to_ignore,
    init_git_repository,
    publish_source,
    read_head_commit,
    run_git,
    write_consumer,
    write_source,
)

SAMPLE_PACKS = {"python-core": ["sample-error"]}


@register_fixture
class FindingFactory(ModelFactory[Finding]):
    file = "src/service.py"
    severity = "warning"


@pytest.fixture(scope="session")
def sample_repository() -> Path:
    return SAMPLE_REPOSITORY


@pytest.fixture
def repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def run_rulepack(
    *,
    repository_root: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        command: str, *arguments: str, working_directory: Path = repository_root
    ) -> subprocess.CompletedProcess[str]:
        cli_arguments = [command, *arguments]
        capsys.readouterr()
        root_logger = logging.getLogger()
        package_logger = logging.getLogger("rulepack")
        previous_level = root_logger.level
        previous_package_level = package_logger.level
        try:
            with monkeypatch.context() as invocation:
                invocation.chdir(working_directory)
                invocation.setattr(root_logger, "handlers", [])
                return_code = cli.main(cli_arguments)
        except SystemExit as error:
            assert isinstance(error.code, int)
            return_code = error.code
        finally:
            root_logger.setLevel(previous_level)
            package_logger.setLevel(previous_package_level)
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(
            cli_arguments, return_code, captured.out, captured.err
        )

    return run


@pytest.fixture
def git_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repository"
    (repository / ".git").mkdir(parents=True)
    return repository


@pytest.fixture
def write_config(git_repository: Path) -> Callable[..., Path]:
    def write(content: str, name: str = ".rulepack.toml") -> Path:
        path = git_repository / name
        path.write_text(content, encoding="utf-8")
        return path

    return write


@pytest.fixture
def _fail_git_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every subprocess launch fail as if git were not installed."""

    def raise_missing_executable(*_args: object, **_kwargs: object) -> object:
        raise FileNotFoundError("missing executable")

    monkeypatch.setattr(subprocess, "run", raise_missing_executable)


@pytest.fixture
def commit() -> Callable[..., None]:
    def run(repository: Path, message: str = "change") -> None:
        run_git(repository, "add", "--all")
        run_git(repository, "commit", "--quiet", "-m", message)

    return run


@pytest.fixture(scope="session")
def committed_lint_repository(
    sample_repository: Path, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    repository = tmp_path_factory.mktemp("lint-template") / "repository"
    shutil.copytree(
        sample_repository, repository, ignore=shutil.ignore_patterns("__pycache__")
    )
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        return init_git_repository(repository)


@pytest.fixture
def lint_sandbox_path(tmp_path: Path) -> Path:
    return tmp_path / "sandbox"


@pytest.fixture
def _copy_lint_sandbox(
    committed_lint_repository: Path, lint_sandbox_path: Path
) -> None:
    shutil.copytree(
        committed_lint_repository,
        lint_sandbox_path,
        ignore=find_git_maintenance_locks_to_ignore,
    )


@pytest.fixture
def lint_sandbox(lint_sandbox_path: Path, _copy_lint_sandbox: None) -> Path:
    return lint_sandbox_path


@pytest.fixture
def sarif_path(lint_sandbox: Path) -> Path:
    return lint_sandbox / "reports" / "lint.sarif"


@pytest.fixture
def _write_stale_sarif_report(sarif_path: Path) -> None:
    """A report from an earlier run, with one result for the rule `stale`."""
    sarif_path.parent.mkdir()
    sarif_path.write_text(
        '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
        '"results": [{"ruleId": "stale"}]}]}\n',
        encoding="utf-8",
    )


@pytest.fixture
def tool_directory(tmp_path: Path) -> Path:
    return tmp_path / "bin"


@pytest.fixture
def _patch_tool_directories(
    *, tmp_path: Path, tool_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep PATH separate from the empty bundled tool directories."""
    tool_directory.mkdir()
    monkeypatch.setenv("PATH", str(tool_directory))
    monkeypatch.setattr("sysconfig.get_path", lambda _name: str(tmp_path))
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))


@pytest.fixture(autouse=True)
def _isolate_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture
def cache_directory(tmp_path: Path) -> Path:
    return tmp_path / "cache" / "rulepack" / "sources"


@pytest.fixture(scope="session")
def published_source_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    template = tmp_path_factory.mktemp("published-source")
    work = template / "source"
    bare = template / "source.git"
    write_source(root=work, packs=SAMPLE_PACKS)
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        publish_source(work, bare)
        run_git(work, "remote", "set-url", "origin", "../source.git")
        run_git(bare, "remote", "remove", "origin")
    return template


@pytest.fixture
def source_work(tmp_path: Path) -> Path:
    work = tmp_path / "source"
    write_source(root=work, packs=SAMPLE_PACKS)
    return work


@pytest.fixture(params=["bad/name", ""], ids=["slash", "empty"])
def bad_pack_name(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def _write_invalid_pack_manifest(source_work: Path, bad_pack_name: str) -> None:
    (source_work / "packs.toml").write_text(
        f'[packs."{bad_pack_name}"]\nchecks = []\n', encoding="utf-8"
    )


@pytest.fixture
def source_url(source_work: Path, published_source_template: Path) -> str:
    shutil.copytree(published_source_template / "source" / ".git", source_work / ".git")
    bare = shutil.copytree(
        published_source_template / "source.git", source_work.with_suffix(".git")
    )
    return bare.as_uri()


@pytest.fixture
def fresh_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "fresh"
    repository.mkdir()
    return init_git_repository(repository)


@pytest.fixture
def consumer(tmp_path: Path, source_url: str) -> Path:
    """A git repo with a bare except, selecting team/python-core from a git source."""
    repository = tmp_path / "consumer"
    write_consumer(repository, f'git = "{source_url}"\nref = "main"\n')
    return init_git_repository(repository)


@pytest.fixture
def locked_consumer(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Path:
    completed = run_rulepack("packs", "lock", working_directory=consumer)
    assert completed.returncode == 0, completed.stderr
    return consumer


@pytest.fixture
def lock_text(locked_consumer: Path) -> str:
    return (locked_consumer / "rulepack.lock").read_text(encoding="utf-8")


@pytest.fixture
def path_consumer(tmp_path: Path, source_work: Path) -> Path:
    """A folder, not a git repo, selecting team/python-core from a path source."""
    repository = tmp_path / "local"
    write_consumer(repository, f'path = "{source_work.as_posix()}"\n')
    return repository


@pytest.fixture
def scan(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[..., tuple[int, dict[str, Any]]]:
    def run(repository: Path, *arguments: str) -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=repository
        )
        return completed.returncode, json.loads(completed.stdout or "{}")

    return run


@pytest.fixture
def append_config(locked_consumer: Path) -> Callable[[str], None]:
    def append(text: str) -> None:
        config = locked_consumer / ".rulepack.toml"
        config.write_text(config.read_text(encoding="utf-8") + text, encoding="utf-8")

    return append


@pytest.fixture
def _remove_manifest(source_work: Path) -> None:
    (source_work / "packs.toml").unlink()


@pytest.fixture
def _write_scan_exclude_config(write_config: Callable[..., Path]) -> None:
    write_config('[scan]\nexclude = ["generated/**"]\n')


@pytest.fixture
def _change_to_git_repository(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repository)


@pytest.fixture
def _write_path_source_config(write_config: Callable[..., Path]) -> None:
    write_config('[sources.team]\npath = "packs/team"\n')


@pytest.fixture
def read_project_files(consumer: Path) -> Callable[[], list[bytes]]:
    def read() -> list[bytes]:
        return [
            (consumer / name).read_bytes()
            for name in (".rulepack.toml", "rulepack.lock")
        ]

    return read


BROKEN_LISTED_PACKS = [
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "typo-check"]\n',
            error="pack 'team/python-core' is missing check 'typo-check'",
        ),
        id="missing-check",
    ),
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "sample-error"]\n',
            error="pack 'team/python-core' lists check 'sample-error' twice",
        ),
        id="repeated-check",
    ),
]


@pytest.fixture(
    params=[
        pytest.param(
            UnbuildablePack(
                manifest='[packs.renamed]\nchecks = ["sample-error"]\n',
                error="source 'team' has no pack 'python-core'",
            ),
            id="missing-pack",
        ),
        *BROKEN_LISTED_PACKS,
    ]
)
def unbuildable_pack(request: pytest.FixtureRequest) -> UnbuildablePack:
    return request.param


@pytest.fixture
def publish_manifest(
    *,
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Push a source commit whose packs.toml is `manifest`; return the commit."""

    def publish(manifest: str) -> str:
        write_source(root=source_work, packs={}, manifest=manifest)
        publish_source(source_work, tmp_path / "source.git")
        return read_head_commit(source_work)

    return publish


@pytest.fixture
def lock_file(consumer: Path) -> Path:
    return consumer / "rulepack.lock"


@pytest.fixture
def git_trace(tmp_path: Path) -> Path:
    return tmp_path / "git.trace"


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    try:
        (source_work / "lint" / "rule-tests" / "linked.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def _freeze_monotonic_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the deadline helper's monotonic clock at 100 seconds."""
    monkeypatch.setattr("rulepack.utils.deadline._monotonic", lambda: 100.0)
