import argparse
import logging
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import get_args

from rulepack.cli.errors import OPERATIONAL_ERRORS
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


def run_doctor() -> int:
    """Print each check; exit 1 when any verified check fails."""
    checks = diagnose_hooks(directory=Path.cwd(), home=Path.home())
    for check in checks:
        sys.stdout.write(
            f"{CHECK_LABELS[check.status]} {check.subject}: {check.message}\n"
        )
    failures = sum(check.status == "fail" for check in checks)
    manual = sum(check.status == "manual" for check in checks)
    sys.stdout.write(f"{failures} failed, {manual} to check by hand.\n")
    return 1 if failures else 0


def deliver_findings(
    *, event: str, min_severity: Severity | None, include_notes: bool, started: float
) -> int:
    """Deliver findings using the harness response format."""
    runner = HookRunner(
        started=started,
        min_severity=min_severity,
        include_notes=include_notes,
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
        return 0
    try:
        findings = runner.report(scans)
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: report unavailable: %s", error)
        return 0
    if not findings:
        return 0
    return harness.write("\n".join(findings))


def main(argv: list[str] | None = None) -> int:
    started = time.monotonic()
    parser = argparse.ArgumentParser(
        prog="rulepack hook", description="Run checks for agent edits and stops."
    )
    events = parser.add_subparsers(dest="event", required=True)
    for event, help_text in (
        ("post-edit", "Scan the files the agent just edited."),
        ("stop", "Scan the changed files when the agent finishes its turn."),
    ):
        event_parser = events.add_parser(event, help=help_text)
        event_parser.add_argument(
            "--notes", action="store_true", help="Show bounded rule notes."
        )
        event_parser.add_argument(
            "--min-severity",
            choices=get_args(Severity),
            help=(
                "Minimum finding severity to report (overrides"
                " [hooks].post_edit_severity or [hooks].stop_severity)."
                " Use 'hint' for full feedback."
            ),
        )
    events.add_parser(
        "doctor", help="Check the agent hook setup without running any hook."
    )
    arguments = parser.parse_args(argv)
    if arguments.event == "doctor":
        return run_doctor()
    return deliver_findings(
        event=arguments.event,
        min_severity=arguments.min_severity,
        include_notes=arguments.notes,
        started=started,
    )
