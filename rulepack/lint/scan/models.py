from pathlib import Path

from pydantic import Field

from rulepack.config import ResolvedConfig, StrictModel
from rulepack.lint.selection import ScanSelection


class LintRun(StrictModel):
    """Inputs for one lint scan."""

    config: ResolvedConfig
    json_output: bool = False
    sgconfig: Path | None = Field(
        default=None,
        description="The ast-grep config to run; None when there are no checks.",
    )

    selection: ScanSelection = Field(default_factory=ScanSelection)
    sarif_path: Path | None = Field(
        default=None, description="Where the scan writes its native SARIF report."
    )
