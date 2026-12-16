import argparse
import logging
import sqlite3
import subprocess
import sys
import time
from enum import IntEnum
from typing import get_args

from rulepack.config import Severity
from rulepack.hook import (
    HookPayload,
    format_findings,
    scan_changed_files,
    scan_edited_projects,
)
from rulepack.lint import StepResult

from .dispatcher import OPERATIONAL_ERRORS
from .runtime_settings import check_runtime_settings

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)


class HookExit(IntEnum):
    QUIET = 0
    # Agents show a hook's stderr to the model when it exits 2.
    REPORT = 2


def main(argv: list[str] | None = None) -> int:
    """Write the event's findings to stderr; a check that cannot run stays quiet."""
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
    scans: list[StepResult] = []
    try:
        check_runtime_settings()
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
    findings = format_findings(scans, include_notes=arguments.notes)
    if not findings:
        return HookExit.QUIET
    sys.stderr.write("\n".join(findings) + "\n")
    return HookExit.REPORT
