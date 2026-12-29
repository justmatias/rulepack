import logging
from typing import Annotated, assert_never

import typer
from pydantic import Field

from rulepack.cli.output import write_json_output
from rulepack.core.shared import StrictModel
from rulepack.engine import Finding
from rulepack.lint import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
)

logger = logging.getLogger(__name__)

StepJsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]


class StepReport(StrictModel):
    """One step's `--json` form."""

    ok: bool = Field(
        description="False when the step found a problem or could not finish."
    )
    skipped: str | None = Field(
        default=None, description="Why the step did not run; None when it ran."
    )
    findings: list[str | Finding] = Field(
        default_factory=list,
        description="Diagnostics from a step that went wrong, or check matches.",
    )


def build_step_report(step: StepResult) -> StepReport:
    match step:
        case StepPassed():
            return StepReport(ok=True)
        case StepSkipped(reason=reason):
            return StepReport(ok=True, skipped=reason)
        case StepFailedFindings(findings=findings):
            return StepReport(ok=False, findings=[*findings])
        case StepFailedError(messages=messages):
            return StepReport(ok=False, findings=[*messages])
        case StepFailedReport():
            return StepReport(ok=False)
        case _ as unreachable:
            assert_never(unreachable)


def log_step_messages(result: StepResult) -> None:
    match result:
        case StepFailedError(messages=messages):
            for message in messages:
                logger.error("%s", message)
        case StepPassed() | StepSkipped() | StepFailedFindings() | StepFailedReport():
            pass
        case _ as unreachable:
            assert_never(unreachable)


def report_results(
    *, command: str, results: dict[str, StepResult], json_output: bool
) -> bool:
    """Log each step's outcome; True when every step passed or was skipped."""
    succeeded = True
    for name, result in results.items():
        match result:
            case StepSkipped(reason=reason):
                logger.info("%s: %s skipped (%s)", command, name, reason)
            case StepPassed():
                logger.info("%s: %s OK", command, name)
            case StepFailedFindings() | StepFailedError() | StepFailedReport():
                logger.error("%s: %s FAILED", command, name)
                succeeded = False
            case _ as unreachable:
                assert_never(unreachable)
    if json_output:
        serialized = {
            name: build_step_report(result).model_dump()
            for name, result in results.items()
        }
        write_json_output(serialized)
    return succeeded
