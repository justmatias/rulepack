from pathlib import Path

from pydantic import Field

from rulepack.utils import StrictModel


class ScanSelection(StrictModel):
    """The files one lint scan reads."""

    files: list[Path] | None = Field(
        default=None, description="Selected paths, or None for a full scan."
    )
    diff_base: str | None = Field(
        default=None,
        description=(
            "The commit the changed files were compared with; None when the files "
            "are not the changed ones or there is no commit to compare with."
        ),
    )
