import argparse
import logging
import sqlite3
import subprocess
import sys
import time
from typing import get_args

from rulepack.config import Severity
from rulepack.hook import (
    HookRunner,
    ProjectScan,
    select_harness,
)

from .dispatcher import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)


def main(argv: list[str] | None = None) -> int:
    """Deliver findings using the harness response format."""
    started = time.monotonic()
    parser = argparse.ArgumentParser(
        prog="rulepack hook", description="Run checks for agent edits and stops."
    )
    parser.add_argument("event", choices=("post-edit", "stop"))
    parser.add_argument("--notes", action="store_true", help="Show bounded rule notes.")
    parser.add_argument(
        "--min-severity",
        choices=get_args(Severity),
        help=(
            "Minimum finding severity to report (overrides [hooks].post_edit_severity"
            " or [hooks].stop_severity). Use 'hint' for full feedback."
        ),
    )
    arguments = parser.parse_args(argv)
    runner = HookRunner(
        started=started,
        min_severity=arguments.min_severity,
        include_notes=arguments.notes,
        event=arguments.event,
    )
    scans: list[ProjectScan] = []
    try:
        harness = select_harness(sys.stdin.read(), arguments.event)
        payload = harness.normalize(arguments.event)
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
