from pathlib import Path

from pydantic import Field

from rulepack.config import StrictModel


class ScanSelection(StrictModel):
    """The files one lint scan reads."""

    files: list[Path] | None = Field(
        default=None, description="Selected paths, or None for a full scan."
    )
    staged_blobs: dict[Path, str] = Field(
        default_factory=dict,
        description="Blob ID of each staged file, scanned instead of its working copy.",
    )
