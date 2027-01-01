import logging
from typing import Annotated, assert_never

import typer
from pydantic import Field

from rulepack.core.models.lint import (
    Finding,
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
)
from rulepack.core.shared import StrictModel

from .output import write_json_output

logger = logging.getLogger(__name__)

StepJsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]


class StepReport(StrictModel):
    ok: bool
    skipped: str | None = Field(default=None)
    findings: list[str | Finding] = Field(
        default_factory=list,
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


def report_step(
    *, command: str, name: str, step: StepResult, json_output: bool
) -> None:
    """Report how a command's step ended, and exit 1 if it failed."""
    if json_output:
        write_json_output({name: build_step_report(step).model_dump()})
    match step:
        case StepPassed():
            logger.info("%s: %s OK", command, name)
            return
        case StepSkipped(reason=reason):
            logger.info("%s: %s skipped (%s)", command, name, reason)
            return
        case StepFailedError(messages=messages):
            if not json_output:
                logger.error("%s", "\n".join(messages))
        case StepFailedFindings() | StepFailedReport():
            pass
        case _ as unreachable:
            assert_never(unreachable)
    logger.error("%s: %s FAILED", command, name)
    raise typer.Exit(1)
