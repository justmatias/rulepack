from pathlib import Path

from pydantic import Field

from rulepack.config import ResolvedConfig, StrictModel
from rulepack.engine import TextScanResult
from rulepack.lint.models import OutputFormat, StepResult
from rulepack.lint.selection import ScanSelection


class LintRun(StrictModel):
    """Inputs for one lint scan."""

    config: ResolvedConfig
    output: OutputFormat = OutputFormat.TEXT
    sgconfig: Path | None = Field(
        default=None,
        description="The ast-grep config to run; None when there are no checks.",
    )

    selection: ScanSelection = Field(default_factory=ScanSelection)

    @property
    def json_output(self) -> bool:
        return self.output != OutputFormat.TEXT


class LintScanResult(StrictModel):
    """One lint scan's outcome with the files it covered."""

    step: StepResult
    selection: ScanSelection = Field(
        description="The files a rule applied to, or the full-scan marker."
    )
    report: TextScanResult | None = Field(
        default=None, description="ast-grep's own report, for text output."
    )
