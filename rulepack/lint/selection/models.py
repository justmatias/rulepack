from pathlib import Path
from typing import assert_never

from pydantic import Field

from rulepack.core.shared import StrictModel


class FullScan(StrictModel):
    """Every file under the config root."""


class EmptySelection(StrictModel):
    """No file to scan."""


class ExplicitFiles(StrictModel):
    """Files the caller named."""

    files: list[Path] = Field(min_length=1, description="Selected paths.")


class ChangedSelection(StrictModel):
    """The changed files."""

    files: list[Path] = Field(min_length=1, description="Changed paths.")
    diff_base: str | None = Field(
        description=(
            "The commit the files were compared with; None before the first commit."
        )
    )


type ScanSelection = FullScan | EmptySelection | ExplicitFiles | ChangedSelection


def list_selected_files(selection: ScanSelection) -> list[Path]:
    """The files the selection names; a full scan names none."""
    match selection:
        case ExplicitFiles(files=files) | ChangedSelection(files=files):
            return files
        case FullScan() | EmptySelection():
            return []
        case _ as unreachable:
            assert_never(unreachable)


def find_diff_base(selection: ScanSelection) -> str | None:
    """The commit the selected files were compared with, when there is one."""
    match selection:
        case ChangedSelection(diff_base=diff_base):
            return diff_base
        case FullScan() | EmptySelection() | ExplicitFiles():
            return None
        case _ as unreachable:
            assert_never(unreachable)
