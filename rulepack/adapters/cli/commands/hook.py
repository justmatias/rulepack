import difflib
import logging
import sys
import time
from pathlib import Path
from typing import Annotated

import typer

from rulepack.adapters.harnesses import select_harness, write_settings_file
from rulepack.core.hook import (
    HOOK_ERRORS,
    diagnose_hooks,
    plan_install,
    plan_uninstall,
    run_hook_event,
)
from rulepack.core.models.hook import (
    HARNESS_SETUPS,
    BlockedPlan,
    DoctorStatus,
    HarnessSetup,
    HookEvent,
    SettingsChange,
    SettingsPlan,
)
from rulepack.core.ports import HookEventPorts, HookSetupPorts
from rulepack.core.shared import Severity
from rulepack.injections import build_container

# Intra-package import within adapters/cli (absolute import is a deep import).
# ast-grep-ignore: no-parent-relative-import
from ..output import write_output

logger = logging.getLogger(__name__)

CHECK_LABELS: dict[DoctorStatus, str] = {
    "pass": "PASS ",
    "fail": "FAIL ",
    "manual": "CHECK",
}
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
    try:
        harness = select_harness(sys.stdin.read(), event)
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: scan incomplete: %s", error)
        return
    outcome = run_hook_event(
        request=harness.request,
        event=event,
        report_errors=harness.report_errors,
        min_severity=min_severity,
        started=started,
        ports=build_container().get(HookEventPorts),
    )
    for warning in outcome.warnings:
        logger.warning("%s", warning)
    if not outcome.lines:
        return
    result = harness.write("\n".join(outcome.lines))
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    if result.exit_code:
        raise typer.Exit(result.exit_code)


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
    checks = diagnose_hooks(
        directory=Path.cwd(),
        home=Path.home(),
        ports=build_container().get(HookSetupPorts),
    )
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


def write_manual_entry(*, plan: SettingsPlan | BlockedPlan, location: str) -> None:
    if plan.manual_entry:
        write_output(f"Add this to {location} by hand:\n{plan.manual_entry}")


def apply_plan(
    *,
    plan: SettingsPlan | BlockedPlan,
    dry_run: bool,
    done: str,
    nothing: str,
    unchanged: str,
) -> None:
    """Show the plan's messages, then write each change or show it on a dry run."""
    for warning in plan.warnings:
        logger.warning("rulepack: %s", warning)
    for line in plan.notes:
        write_output(f"{line}\n")
    if isinstance(plan, BlockedPlan):
        logger.error("rulepack: %s", plan.error)
        logger.error("rulepack: %s", unchanged)
        write_manual_entry(plan=plan, location=plan.locations[0])
        raise typer.Exit(1)
    if not plan.changes:
        write_output(f"Nothing to {nothing} {' or '.join(plan.locations)}.\n")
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
            write_manual_entry(plan=plan, location=change.location)
            failed = True
            continue
        write_output(done.format(", ".join(change.commands), change.location) + "\n")
    if failed:
        raise typer.Exit(1)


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
        harness=setup,
        user_scope=user_scope,
        directory=Path.cwd(),
        home=Path.home(),
        ports=build_container().get(HookSetupPorts),
    )
    apply_plan(
        plan=plan,
        dry_run=dry_run,
        done="Added {} to {}.",
        nothing="add to",
        unchanged=f"{plan.locations[0]} was not changed.",
    )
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
        harness=setup,
        user_scope=user_scope,
        directory=Path.cwd(),
        home=Path.home(),
        ports=build_container().get(HookSetupPorts),
    )
    apply_plan(
        plan=plan,
        dry_run=dry_run,
        done="Removed {} from {}.",
        nothing="remove from",
        unchanged="No file was changed.",
    )
