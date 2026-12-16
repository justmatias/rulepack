import argparse
import logging
import sqlite3
import subprocess
import sys
import time
from typing import get_args

from rulepack.config import Severity
from rulepack.hook import (
    HookPayload,
    ProjectScan,
    report_pending_deliveries,
    scan_changed_files,
    scan_edited_projects,
    select_delivery,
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
    scans: list[ProjectScan] = []
    try:
        payload = HookPayload.model_validate_json(sys.stdin.read())
        if arguments.event == "post-edit":
            # extend retains completed scans if a later project raises.
            scans.extend(
                scan_edited_projects(
                    payload=payload,
                    started=started,
                    min_severity=arguments.min_severity,
                )
            )
        elif not payload.is_stop_continuation():
            scans.append(
                scan_changed_files(
                    directory=payload.resolve_directory(),
                    session=payload.session_id,
                    started=started,
                    min_severity=arguments.min_severity,
                )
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
        findings = report_pending_deliveries(
            pending=scans, include_notes=arguments.notes, event=arguments.event
        )
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: report unavailable: %s", error)
        return 0
    if not findings:
        return 0
    delivery = select_delivery(arguments.event, payload)
    return delivery.write("\n".join(findings))
