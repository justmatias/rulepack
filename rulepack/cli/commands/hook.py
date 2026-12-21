import logging
import sqlite3
import subprocess
import sys
import time
from typing import Annotated, Literal

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.config import Severity
from rulepack.hook import (
    HookRunner,
    ProjectScan,
    select_harness,
)

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)


def deliver(
    *,
    event: Annotated[Literal["post-edit", "stop"], typer.Argument()],
    notes: Annotated[
        bool, typer.Option("--notes", help="Show bounded rule notes.")
    ] = False,
    min_severity: Annotated[
        Severity | None,
        typer.Option(
            help="Minimum severity (default: error for post-edit, warning for stop).",
        ),
    ] = None,
) -> None:
    """Run checks for agent edits and stops."""
    # Harnesses show the hook's stderr to the agent, so keep lint's info logs out.
    logging.getLogger("rulepack").setLevel(logging.WARNING)
    started = time.monotonic()
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
        include_notes=notes,
        event=event,
    )
    scans: list[ProjectScan] = []
    try:
        harness = select_harness(sys.stdin.read(), event)
        payload = harness.normalize()
        scans.extend(
            item
            for item in runner.scan(payload)
            if harness.report_errors or not item.scan.has_engine_error()
        )
    except subprocess.TimeoutExpired:
        logger.warning(
            "rulepack hook: scan incomplete: timed out (time budget exhausted)"
        )
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: scan incomplete: %s", error)
    if not scans:
        return
    try:
        findings = runner.report(scans)
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: report unavailable: %s", error)
        return
    if not findings:
        return
    raise typer.Exit(harness.write("\n".join(findings)))
