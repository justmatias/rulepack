import io
from pathlib import Path

from pydantic import BaseModel, Field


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


class EditedFile(BaseModel):
    """An existing file that init reads before it adds to it."""

    path: Path = Field(description="The file init reads.")
    option: str = Field(description="The init option that makes init read the file.")


class UnusableConfig(BaseModel):
    """A config file init cannot extend, and the error it should report."""

    path: Path
    content: str
    message: str
