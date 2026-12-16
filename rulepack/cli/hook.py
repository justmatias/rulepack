import argparse
import logging
import subprocess
import sys
import time
from enum import IntEnum
from typing import get_args

from rulepack.config import Severity
from rulepack.hook import (
    HookPayload,
    find_new_stop_findings,
    find_post_edit_findings,
)

from .options import OPERATIONAL_ERRORS

logger = logging.getLogger(__name__)

HOOK_ERRORS: tuple[type[Exception], ...] = (
    *OPERATIONAL_ERRORS,
    OSError,
    RuntimeError,
    ValueError,
)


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
        default=None,
        help=(
            "Minimum finding severity to report (overrides [hooks].post_edit_severity"
            " or [hooks].stop_severity). Use 'hint' for full feedback."
        ),
    )
    arguments = parser.parse_args(argv)
    try:
        payload = HookPayload.model_validate_json(sys.stdin.read())
        if arguments.event == "post-edit":
            findings = find_post_edit_findings(
                payload=payload,
                started=started,
                include_notes=arguments.notes,
                min_severity=arguments.min_severity,
            )
        elif payload.is_stop_continuation():
            findings = []
        else:
            findings = find_new_stop_findings(
                directory=payload.resolve_directory(),
                session=payload.session_id,
                started=started,
                include_notes=arguments.notes,
                min_severity=arguments.min_severity,
            )
    except subprocess.TimeoutExpired:
        logger.warning("rulepack hook: timed out (time budget exhausted)")
        return HookExit.QUIET
    except HOOK_ERRORS as error:
        logger.warning("rulepack hook: %s", error)
        return HookExit.QUIET
    if not findings:
        return HookExit.QUIET
    sys.stderr.write("\n".join(findings) + "\n")
    return HookExit.REPORT
