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
    HookAgent,
    HookRunner,
    ProjectScan,
    format_uninstall_result,
    select_harness,
    uninstall_agent_hooks,
)

logger = logging.getLogger(__name__)

HOOK_ERRORS = (*OPERATIONAL_ERRORS, RuntimeError, sqlite3.OperationalError, ValueError)


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack hook", description="Run or manage agent hooks."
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
            help=(
                "Minimum finding severity to report (default: 'error' for post-edit,"
                " 'warning' for stop). Use 'hint' for full feedback."
            ),
        )

    uninstall_parser = commands.add_parser(
        "uninstall",
        help="Remove Rulepack entries from an agent's hook configuration.",
    )
    uninstall_parser.add_argument(
        "--agent",
        required=True,
        choices=tuple(agent.value for agent in HookAgent),
        help="Agent configuration to update.",
    )
    uninstall_parser.add_argument(
        "--global",
        dest="global_scope",
        action="store_true",
        help="Target the user-level configuration instead of the current project.",
    )
    uninstall_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview removals without modifying any file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run an agent hook event or manage agent hook configurations."""
    started = time.monotonic()
    arguments = parse_arguments(argv)

    if arguments.command == "uninstall":
        result = uninstall_agent_hooks(
            agent=HookAgent(arguments.agent),
            global_scope=arguments.global_scope,
            dry_run=arguments.dry_run,
        )
        sys.stdout.write(format_uninstall_result(result, cwd=Path.cwd()))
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
