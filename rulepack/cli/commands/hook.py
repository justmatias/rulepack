import argparse
import logging
import sqlite3
import subprocess
import sys
import time
from typing import get_args

from rulepack.cli.errors import OPERATIONAL_ERRORS
from rulepack.config import Severity
from rulepack.hook import (
    HookRunner,
    ProjectScan,
    format_status_report,
    inspect_hook_status,
    select_harness,
)

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack hook", description="Run or inspect agent hooks."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for event in ("post-edit", "stop"):
        event_parser = commands.add_parser(
            event, help=f"Run checks for agent {event} events."
        )
        event_parser.add_argument(
            "--notes", action="store_true", help="Show bounded rule notes."
        )
        event_parser.add_argument(
            "--min-severity",
            choices=get_args(Severity),
            default=None,
            help=(
                "Minimum finding severity to report (default: 'error' for post-edit,"
                " 'warning' for stop). Use 'hint' for full feedback."
            ),
        )
    status_parser = commands.add_parser(
        "status",
        help="Show configured agent hooks across project and global settings.",
    )
    status_parser.add_argument(
        "--json", action="store_true", help="Print the hook inventory as JSON."
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run an agent hook event or inspect configured hooks."""
    started = time.monotonic()
    arguments = parse_arguments(argv)
    if arguments.command == "status":
        report = inspect_hook_status()
        output = (
            report.model_dump_json(indent=2) + "\n"
            if arguments.json
            else format_status_report(report)
        )
        sys.stdout.write(output)
        return 0
    runner = HookRunner(
        started=started,
        min_severity=arguments.min_severity,
        include_notes=arguments.notes,
        event=arguments.command,
    )
    scans: list[ProjectScan] = []
    try:
        harness = select_harness(sys.stdin.read(), arguments.command)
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
