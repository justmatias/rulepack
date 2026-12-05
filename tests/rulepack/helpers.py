import subprocess
from pathlib import Path
from typing import Protocol


class CommitRepository(Protocol):
    def __call__(self, repository: Path, message: str = "change") -> None: ...


class WriteConfig(Protocol):
    def __call__(self, content: str, name: str = ".rulepack.toml") -> Path: ...


class AppendConfig(Protocol):
    def __call__(self, content: str, /) -> None: ...


class RunRulepack(Protocol):
    def __call__(
        self, command: str, *arguments: str, working_directory: Path
    ) -> subprocess.CompletedProcess[str]: ...


def run_git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def init_git_repository(repository: Path) -> Path:
    run_git(repository, "init", "--quiet", "--initial-branch=main")
    run_git(repository, "config", "user.email", "tests@example.invalid")
    run_git(repository, "config", "user.name", "Tests")
    run_git(repository, "config", "commit.gpgsign", "false")
    run_git(repository, "add", "--all")
    run_git(repository, "commit", "--quiet", "--allow-empty", "-m", "initial")
    return repository


def list_relative_names(paths: list[Path], repository: Path) -> list[str]:
    return [path.relative_to(repository).as_posix() for path in paths]
