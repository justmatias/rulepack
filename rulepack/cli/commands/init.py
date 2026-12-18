import argparse
import logging
import sys
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, find_git_root
from rulepack.init import InitPlan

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


def ask_yes_no(question: str) -> bool:
    sys.stderr.write(f"{question} [y/N] ")
    sys.stderr.flush()
    return sys.stdin.readline().strip().lower() in {"y", "yes"}


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack init",
        description=(
            "Scaffold the rules-as-checks layout: .rulepack.toml, and with "
            f"--local-checks an empty {CHECKS_DIR_NAME}/rules/ folder for the repo's "
            "checks. "
            "Shows the plan and waits for confirmation."
        ),
    )
    parser.add_argument(
        "--local-checks",
        action="store_true",
        help=(
            f"Create {CHECKS_DIR_NAME}/rules/ for this repo's own checks. "
            "Only used when creating a new config."
        ),
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan and write nothing."
    )
    parser.add_argument(
        "--yes", action="store_true", help="Write without asking for confirmation."
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """`rulepack init`: scaffold the rules-as-checks layout in any repo.

    It shows every file it would write and waits for confirmation.
    """
    arguments = parse_arguments(argv)
    current_directory = Path.cwd().resolve()
    root = find_git_root(current_directory) or current_directory
    plan = InitPlan.build(root=root, local_checks=arguments.local_checks)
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
