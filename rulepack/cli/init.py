import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from rulepack.config import (
    CONFIG_FILE_NAME,
    LOCK_FILE_NAME,
    ProjectConfig,
    find_git_root,
)
from rulepack.errors import OperationalError
from rulepack.init import (
    POE_TASKS_FILE,
    PRE_COMMIT_CONFIG,
    PYPROJECT,
    WORKFLOW,
    InitOptions,
    PlannedFile,
    build_plan,
    lock_init_sources,
    write_plan,
)
from rulepack.lint import OutputFormat, lint_project

from .dispatcher import OPERATIONAL_ERRORS
from .options import add_source_option, parse_pack_argument
from .report import report_results

logger = logging.getLogger(__name__)


def show_plan(plan: list[PlannedFile], root: Path) -> None:
    for planned in plan:
        logger.info("  %-16s %s", planned.action, planned.path.relative_to(root))


def ask_yes_no(question: str) -> bool:
    sys.stderr.write(f"{question} [y/N] ")
    sys.stderr.flush()
    return sys.stdin.readline().strip().lower() in {"y", "yes"}


def choose_checks_dir(arguments: argparse.Namespace) -> str | None:
    """--checks-dir, or the person's answer when nobody passed it.

    Only a person at a terminal is asked; --yes, --dry-run, scripts and agents get
    the default, a repo that keeps its checks elsewhere.
    """
    checks_dir: str | None = arguments.checks_dir
    can_ask = sys.stdin.isatty() and not arguments.yes and not arguments.dry_run
    if checks_dir is not None or not can_ask:
        return checks_dir
    default_checks_dir = ProjectConfig().checks_dir.as_posix()
    keeps_own_checks = ask_yes_no(
        f"Keep this repo's own checks in {default_checks_dir}/?"
    )
    return default_checks_dir if keeps_own_checks else None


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
            "--checks-dir empty rules/ and rule-tests/ folders for the repo's checks. "
            "Shows the plan and waits for confirmation."
        ),
    )
    parser.add_argument(
        "--checks-dir",
        type=parse_relative_folder,
        help=(
            "Keep this repo's own checks in this folder (for example lint). "
            "Without it, the repo only consumes checks kept elsewhere."
        ),
    )
    parser.add_argument(
        "--pre-commit",
        action="store_true",
        help=f"Add the rulepack hooks to {PRE_COMMIT_CONFIG}, pinned to this version.",
    )
    parser.add_argument(
        "--ci",
        choices=["github"],
        help=f"Write {WORKFLOW.as_posix()}, which runs rulepack lint and test.",
    )
    parser.add_argument(
        "--poe",
        action="store_true",
        help=(
            f"Add lint-rules and lint-rules-changed poe tasks to {PYPROJECT}, "
            f"or to {POE_TASKS_FILE} when the repo has no {PYPROJECT}."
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
        plan = build_plan(
            root=root,
            options=InitOptions(
                sources=arguments.source,
                packs=arguments.pack,
                pre_commit=arguments.pre_commit,
                ci=arguments.ci,
                poe=arguments.poe,
            ),
            choose_checks_dir=lambda: choose_checks_dir(arguments),
        )
    except OperationalError as error:
        logger.error("rulepack init: %s", error)
        return 2
    logger.info("init: plan for %s", root)
    show_plan(plan, root)
    if arguments.pack:
        logger.info("  %-16s %s", "select packs", CONFIG_FILE_NAME)
    uses_packs = bool(arguments.source or arguments.pack)
    if uses_packs:
        logger.info("  %-16s %s", "lock sources", LOCK_FILE_NAME)
    if not uses_packs and all(planned.action == "exists, skipped" for planned in plan):
        logger.info("init: nothing to write")
        return 0
    if arguments.dry_run:
        logger.info("init: dry run, nothing written")
        return 0
    if not arguments.yes and not ask_yes_no("Write these files?"):
        logger.info("init: nothing written")
        return 1
    write_plan(plan)
    lock_init_sources(root=root, packs=arguments.pack, sources=arguments.source)
    logger.info("init: done; running rulepack lint on the new layout")
    try:
        scan = lint_project(start=root)
    except OPERATIONAL_ERRORS as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report_results(command="lint", results={"scan": scan}, output=OutputFormat.TEXT)
    return 0 if scan.ok else 1
