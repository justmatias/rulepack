import argparse
import logging
import os
import sys
from collections import Counter
from pathlib import Path

from rulepack.config import (
    CONFIG_FILE_NAME,
    LOCK_FILE_NAME,
    find_git_root,
    resolve_config,
)
from rulepack.lint import cli as lint_cli
from rulepack.packs import (
    add_packs,
    add_source_option,
    lock_project_sources,
    parse_pack_argument,
)
from rulepack.utils import write_text_atomically

from .plan import (
    POE_TASKS_FILE,
    PRE_COMMIT_CONFIG,
    PYPROJECT,
    WORKFLOW,
    InitError,
    InitOptions,
    PlannedFile,
    build_plan,
)

logger = logging.getLogger(__name__)

DEFAULT_CHECKS_DIR = "lint"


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
    keeps_own_checks = ask_yes_no(
        f"Keep this repo's own checks in {DEFAULT_CHECKS_DIR}/?"
    )
    return DEFAULT_CHECKS_DIR if keeps_own_checks else None


def write_plan(plan: list[PlannedFile]) -> None:
    for planned in plan:
        if planned.action == "exists, skipped":
            continue
        planned.path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomically(
            path=planned.path.resolve(),
            text=planned.content.replace("\n", os.linesep),
            creation_mode=0o666,
        )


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


def lock_init_sources(root: Path, arguments: argparse.Namespace) -> None:
    if arguments.pack:
        add_packs(
            config=resolve_config(start=root),
            references=arguments.pack,
            arguments=arguments.source,
        )
    elif arguments.source:
        # Keep pins already in rulepack.lock so a rerun after a failed fetch
        # finishes the lock instead of skipping it.
        logger.info("init: locking the sources in rulepack.lock")
        config = resolve_config(start=root)
        lock = lock_project_sources(config=config)
        logger.info(
            "packs: locked %d source(s) in %s", len(lock.sources), config.lock_file
        )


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
    except InitError as error:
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
    lock_init_sources(root, arguments)
    logger.info("init: done; running rulepack lint on the new layout")
    return lint_cli.main([], start=root)
