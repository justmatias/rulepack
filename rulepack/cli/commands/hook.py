import difflib
import logging
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.cli.output import write_output
from rulepack.config import Severity
from rulepack.hook import (
    HARNESS_SETUPS,
    HarnessSetup,
    HookEvent,
    HookRunner,
    InstallPlan,
    ProjectScan,
    SettingsChange,
    diagnose_hooks,
    plan_install,
    plan_uninstall,
    select_harness,
    write_settings_file,
)

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)
CHECK_LABELS = {"pass": "PASS ", "fail": "FAIL ", "manual": "CHECK"}
HARNESS_SLUGS = ", ".join(setup.slug for setup in HARNESS_SETUPS)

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


# A list, so that a repeated --harness is refused instead of dropping all but one.
HarnessOption = Annotated[
    list[str] | None,
    typer.Option(
        "--harness",
        metavar="NAME",
        help=f"Agent whose settings to change, one per run: {HARNESS_SLUGS}.",
    ),
]
GlobalOption = Annotated[
    bool,
    typer.Option(
        "--global", help="Change this user's settings, which apply to every project."
    ),
]
DryRunOption = Annotated[
    bool, typer.Option("--dry-run", help="Show the change and write nothing.")
]


def deliver(
    *,
    event: HookEvent,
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
    deliver(event="post-edit", min_severity=min_severity)


@app.command("stop")
def stop(
    *,
    min_severity: MinSeverityOption = None,
) -> None:
    """Scan the changed files when the agent finishes its turn."""
    deliver(event="stop", min_severity=min_severity)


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


def select_setup(names: list[str] | None) -> HarnessSetup:
    setups = {setup.slug: setup for setup in HARNESS_SETUPS}
    if names is None or len(names) != 1 or names[0] not in setups:
        raise typer.BadParameter(
            f"pass exactly one of {HARNESS_SLUGS}", param_hint="--harness"
        )
    return setups[names[0]]


def fail_install(plan: InstallPlan, reason: str) -> NoReturn:
    logger.error("rulepack: %s", reason)
    logger.error("rulepack: %s was not changed.", plan.location)
    if plan.manual_entry:
        write_output(f"Add this to {plan.location} by hand:\n{plan.manual_entry}")
    raise typer.Exit(1)


def write_diff(change: SettingsChange) -> None:
    write_output(f"Would write {change.path}:\n")
    lines = difflib.unified_diff(
        change.before.splitlines(),
        change.after.splitlines(),
        fromfile=change.location,
        tofile=change.location,
        lineterm="",
    )
    write_output("".join(f"{line}\n" for line in lines))


def apply_install_plan(*, plan: InstallPlan, dry_run: bool) -> None:
    if plan.error is not None:
        fail_install(plan, plan.error)
    if not plan.added:
        write_output(f"Nothing to add to {plan.location}.\n")
        return
    if dry_run:
        write_diff(plan)
        return
    try:
        write_settings_file(path=plan.path, text=plan.after)
    except OSError as error:
        fail_install(plan, f"Cannot write {plan.location}: {error}")
    write_output(f"Added {', '.join(plan.added)} to {plan.location}.\n")


@app.command("install")
def install(
    *,
    harness: HarnessOption = None,
    user_scope: GlobalOption = False,
    dry_run: DryRunOption = False,
) -> None:
    """Register the post-edit and stop hooks in an agent's settings file."""
    setup = select_setup(harness)
    plan = plan_install(
        harness=setup, user_scope=user_scope, directory=Path.cwd(), home=Path.home()
    )
    for warning in plan.warnings:
        logger.warning("rulepack: %s", warning)
    for line in plan.present:
        write_output(f"{line}\n")
    apply_install_plan(plan=plan, dry_run=dry_run)
    write_output(f"Still to do for {setup.name}: {setup.manual_check}\n")
    write_output("Check the setup with `rulepack hook doctor`.\n")


@app.command("uninstall")
def uninstall(
    *,
    harness: HarnessOption = None,
    user_scope: GlobalOption = False,
    dry_run: DryRunOption = False,
) -> None:
    """Remove the rulepack hooks from an agent's settings file."""
    setup = select_setup(harness)
    plan = plan_uninstall(
        harness=setup, user_scope=user_scope, directory=Path.cwd(), home=Path.home()
    )
    for warning in plan.warnings:
        logger.warning("rulepack: %s", warning)
    if plan.error is not None:
        logger.error("rulepack: %s", plan.error)
        logger.error("rulepack: No file was changed.")
        raise typer.Exit(1)
    for line in plan.kept:
        write_output(f"{line}\n")
    if not plan.changes:
        write_output(f"Nothing to remove from {' or '.join(plan.locations)}.\n")
        return
    failed = False
    for change in plan.changes:
        if dry_run:
            write_diff(change)
            continue
        try:
            write_settings_file(path=change.path, text=change.after)
        except OSError as error:
            logger.error("rulepack: Cannot write %s: %s", change.location, error)
            logger.error("rulepack: %s was not changed.", change.location)
            failed = True
            continue
        write_output(f"Removed {', '.join(change.removed)} from {change.location}.\n")
    if failed:
        raise typer.Exit(1)
