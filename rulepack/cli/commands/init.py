import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from rulepack.cli.options import add_source_option, parse_pack_argument
from rulepack.config import (
    CONFIG_FILE_NAME,
    LOCK_FILE_NAME,
    find_git_root,
)
from rulepack.errors import OperationalError
from rulepack.init import InitOptions, InitPlan

logger = logging.getLogger(__name__)


FILE_ACTION_LABELS = {"create": "create", "skip": "exists, skipped"}


def show_plan(plan: InitPlan) -> None:
    logger.info("init: plan for %s", plan.root)
    for planned in plan.files:
        logger.info(
            "  %-16s %s",
            FILE_ACTION_LABELS[planned.action],
            planned.path.relative_to(plan.root),
        )
    if plan.packs:
        logger.info("  %-16s %s", "select packs", CONFIG_FILE_NAME)
    if plan.locks_sources:
        logger.info("  %-16s %s", "lock sources", LOCK_FILE_NAME)


def ask_yes_no(question: str) -> bool:
    sys.stderr.write(f"{question} [y/N] ")
    sys.stderr.flush()
    return sys.stdin.readline().strip().lower() in {"y", "yes"}


def parse_relative_folder(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise argparse.ArgumentTypeError(f"'{value}' must be a folder inside the repo")
    return path.as_posix()


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack init",
        description=(
            "Scaffold the rules-as-checks layout: .rulepack.toml, and with "
            "--checks-dir an empty rules/ folder for the repo's checks. "
            "Shows the plan and waits for confirmation."
        ),
    )
    parser.add_argument(
        "--checks-dir",
        type=parse_relative_folder,
        help=(
            "Keep this repo's own checks in this folder (for example lint). "
            "Only used when creating a new config."
        ),
    )
    add_source_option(
        parser,
        "Declare a git pack source and lock it in rulepack.lock. "
        "Repeatable. The final @ separates the URL and ref.",
    )
    parser.add_argument(
        "--pack",
        type=parse_pack_argument,
        action="append",
        default=[],
        metavar="SOURCE/PACK",
        help="Select and lock a pack. Repeatable.",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan and write nothing."
    )
    parser.add_argument(
        "--yes", action="store_true", help="Write without asking for confirmation."
    )
    arguments = parser.parse_args(argv)
    name_counts = Counter(source.name for source in arguments.source)
    if duplicates := sorted(name for name, count in name_counts.items() if count > 1):
        parser.error(f"--source names must be unique: {', '.join(duplicates)}")
    return arguments


def main(argv: list[str] | None = None) -> int:
    """`rulepack init`: scaffold the rules-as-checks layout in any repo.

    It shows every file it would write and waits for confirmation.
    """
    arguments = parse_arguments(argv)
    current_directory = Path.cwd().resolve()
    root = find_git_root(current_directory) or current_directory
    try:
        plan = InitPlan.build(
            root=root,
            options=InitOptions(
                sources=arguments.source,
                packs=arguments.pack,
                checks_dir=arguments.checks_dir,
            ),
        )
    except OperationalError as error:
        logger.error("rulepack init: %s", error)
        return 2
    show_plan(plan)
    if plan.changes_nothing:
        logger.info("init: nothing to write")
        return 0
    if arguments.dry_run:
        logger.info("init: dry run, nothing written")
        return 0
    if not arguments.yes and not ask_yes_no("Write these files?"):
        logger.info("init: nothing written")
        return 1
    plan.apply()
    logger.info("init: done. Run 'rulepack lint' to check your project.")
    return 0
