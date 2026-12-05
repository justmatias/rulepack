import io
import subprocess
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel


def read_tree(repository: Path) -> dict[str, str]:
    return {
        path.relative_to(repository).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(repository.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(repository).parts
    }


class TerminalInput(io.StringIO):
    """A stdin that reports being a terminal, as when a person runs the command."""

    def isatty(self) -> bool:
        return True


class UnusableConfig(BaseModel):
    """A config file init cannot extend, and the error it should report."""

    path: Path
    content: str
    message: str


class RunInitInTerminal(Protocol):
    def __call__(self, *arguments: str, answers: str) -> int: ...


class RunInit(Protocol):
    def __call__(
        self, *arguments: str, answer: str = ""
    ) -> subprocess.CompletedProcess[str]: ...
