import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.cli import init as init_cli
from tests.init.helpers import EditedFile, TerminalInput, UnusableConfig

from .helpers import InitSetup, UnconfirmedRun


@pytest.fixture
def _fail_pre_commit_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    replace = Path.replace

    def fail_pre_commit(path: Path, target: Path) -> Path:
        if target.name == ".pre-commit-config.yaml":
            raise PermissionError("replacement denied")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_pre_commit)


@pytest.fixture
def run_init(git_repository: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str, answer: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture(params=[(), ("--dry-run",)], ids=["write", "dry-run"])
def init_flags(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(params=["missing/core", "team/core"], ids=["requested", "configured"])
def requested_pack(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _write_pack_config(requested_pack: str, write_config: Callable[..., Path]) -> None:
    if requested_pack == "team/core":
        write_config('packs = ["missing/core"]\n[sources.team]\npath = "."\n')


@pytest.fixture
def run_init_in_terminal(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., int]:
    """Runs init in-process, with `answers` typed into a stdin that is a terminal."""
    monkeypatch.chdir(git_repository)

    def run(*arguments: str, answers: str) -> int:
        monkeypatch.setattr(sys, "stdin", TerminalInput(answers))
        return init_cli.main(list(arguments))

    return run


@pytest.fixture(
    params=[
        ("default_stages: [pre-commit]\n", "has no top-level 'repos:' list"),
        ("repos:\n  - repo: a\nrepos:\n  - repo: b\n", "could not append"),
        ("repos:\n  [{repo: a},\n   {repo: b}]\n", "could not append"),
    ],
    ids=["no-repos", "repeated-repos", "multiline-flow-repos"],
)
def unusable_pre_commit(
    request: pytest.FixtureRequest, git_repository: Path
) -> UnusableConfig:
    content, message = request.param
    path = git_repository / ".pre-commit-config.yaml"
    path.write_text(content, encoding="utf-8")
    return UnusableConfig(path=path, content=content, message=message)


@pytest.fixture(
    params=[(".pre-commit-config.yaml", "--pre-commit"), ("pyproject.toml", "--poe")],
    ids=["pre-commit", "poe"],
)
def edited_file(request: pytest.FixtureRequest, git_repository: Path) -> EditedFile:
    name, option = request.param
    return EditedFile(path=git_repository / name, option=option)


@pytest.fixture(params=["fresh", "existing", "pack-only"])
def init_setup(
    *, request: pytest.FixtureRequest, git_repository: Path, source_url: str
) -> InitSetup:
    """A repository without a layout, one with files init extends, or one with a source."""
    if request.param == "fresh":
        return InitSetup(arguments=("--source", f"team={source_url}@main", "--poe"))
    if request.param == "existing":
        (git_repository / ".rulepack.toml").write_text("[scan]\n", encoding="utf-8")
        (git_repository / "pyproject.toml").write_text(
            '[project]\nname = "demo"\n', encoding="utf-8"
        )
        (git_repository / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: local\n    hooks: []\n", encoding="utf-8"
        )
        return InitSetup(arguments=("--pre-commit", "--poe", "--ci", "github"))
    (git_repository / ".rulepack.toml").write_text(
        f'[sources.team]\ngit = "{source_url}"\nref = "main"\n', encoding="utf-8"
    )
    return InitSetup(arguments=("--pack", "team/python-core"))


@pytest.fixture(
    params=[
        UnconfirmedRun(flags=("--dry-run",), answer="", exit_code=0),
        UnconfirmedRun(flags=(), answer="n\n", exit_code=1),
    ],
    ids=["dry-run", "declined"],
)
def unconfirmed_run(request: pytest.FixtureRequest) -> UnconfirmedRun:
    return request.param
