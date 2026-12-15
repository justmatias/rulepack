import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.cli import init as cli

from .helpers import EditedFile, TerminalInput, UnusableConfig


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
    def run(*arguments: str, answer: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def _write_personal_rule(
    *, tmp_path: Path, sample_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    rules = home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True)
    shutil.copy(
        sample_repository / "lint" / "rules" / "sample-error.yml",
        rules / "personal-error.yml",
    )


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
        return cli.main(list(arguments))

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


@pytest.fixture(
    params=['my"checks', "règles", "back\\slash"],
    ids=["quote", "unicode", "backslash"],
)
def escaped_checks_dir(request: pytest.FixtureRequest) -> str:
    """A folder name that a TOML basic string must escape or keep as Unicode."""
    return request.param
