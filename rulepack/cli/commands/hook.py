import logging
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated, Literal

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.output import write_output
from rulepack.config import Severity
from rulepack.hook import (
    HookRunner,
    ProjectScan,
    diagnose_hooks,
    select_harness,
)

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)
CHECK_LABELS = {"pass": "PASS ", "fail": "FAIL ", "manual": "CHECK"}

app = typer.Typer(
    help="Run checks for agent edits and stops.",
    rich_markup_mode=None,
    no_args_is_help=True,
)

MinSeverityOption = Annotated[
    Severity | None,
    typer.Option(
        help="Minimum severity (default: error for post-edit, warning for stop).",
    ),
]


def _deliver(
    *,
    event: Literal["post-edit", "stop"],
    min_severity: Severity | None,
) -> None:
    # Harnesses show the hook's stderr to the agent, so keep lint's info logs out.
    logging.getLogger("rulepack").setLevel(logging.WARNING)
    started = time.monotonic()
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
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


@app.command("post-edit")
def post_edit(
    *,
    min_severity: MinSeverityOption = None,
) -> None:
    """Scan the files the agent just edited."""
    _deliver(event="post-edit", min_severity=min_severity)


@app.command("stop")
def stop(
    *,
    min_severity: MinSeverityOption = None,
) -> None:
    """Scan the changed files when the agent finishes its turn."""
    _deliver(event="stop", min_severity=min_severity)


@app.command("doctor")
def doctor() -> None:
    """Check the agent hook setup without running any hook."""
    checks = diagnose_hooks(directory=Path.cwd(), home=Path.home())
    for check in checks:
        write_output(f"{CHECK_LABELS[check.status]} {check.subject}: {check.message}\n")
    failures = sum(check.status == "fail" for check in checks)
    manual = sum(check.status == "manual" for check in checks)
    write_output(f"{failures} failed, {manual} to check by hand.\n")
    if failures:
        raise typer.Exit(1)
