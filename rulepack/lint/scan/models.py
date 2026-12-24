from pydantic import Field

from rulepack.config import ResolvedConfig
from rulepack.engine import TextScanResult
from rulepack.lint.models import StepResult
from rulepack.lint.selection import ScanSelection
from rulepack.utils import StrictModel


class LintRun(StrictModel):
    """Inputs for one lint scan."""

    config: ResolvedConfig
    json_output: bool = False
    changed_lines_only: bool = Field(
        default=False,
        description=(
            "Keep only findings on lines changed since the selection's diff base; "
            "scans in JSON mode."
        ),
    )
    selection: ScanSelection = Field(
        default_factory=ScanSelection,
        description="The files to scan; by default, all of them.",
    )


class LintScanResult(StrictModel):
    """One lint scan's outcome with the files it covered."""

    step: StepResult = Field(description="Whether the scan passed, and what it found.")
    selection: ScanSelection = Field(
        description="The files a rule applied to, or the full-scan marker."
    )
    report: TextScanResult | None = Field(
        default=None, description="ast-grep's own report, for text output."
    )
