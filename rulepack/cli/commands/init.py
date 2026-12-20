import logging
import sys
from pathlib import Path
from typing import Annotated

import typer

from rulepack.config import CHECKS_DIR_NAME, find_git_root
from rulepack.init import InitPlan

logger = logging.getLogger(__name__)

app = typer.Typer(add_completion=False, rich_markup_mode=None)

LocalChecks = Annotated[
    bool,
    typer.Option(
        "--local-checks",
        help=(
            f"Create {CHECKS_DIR_NAME}/rules/ for this repo's own checks. "
            "Only used when creating a new config."
        ),
    ),
]
DryRun = Annotated[
    bool, typer.Option("--dry-run", help="Print the plan and write nothing.")
]
AssumeYes = Annotated[
    bool, typer.Option("--yes", help="Write without asking for confirmation.")
]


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


@app.command()
def scaffold(
    *,
    local_checks: LocalChecks = False,
    dry_run: DryRun = False,
    yes: AssumeYes = False,
) -> int:
    """Scaffold the rules-as-checks layout: .rulepack.toml, and with
    --local-checks an empty lint/rules/ folder for the repo's checks.
    Shows the plan and waits for confirmation."""
    current_directory = Path.cwd().resolve()
    root = find_git_root(current_directory) or current_directory
    plan = InitPlan.build(root=root, local_checks=local_checks)
    show_plan(plan)
    if plan.changes_nothing:
        logger.info("init: nothing to write")
        return 0
    if dry_run:
        logger.info("init: dry run, nothing written")
        return 0
    if not yes and not ask_yes_no("Write these files?"):
        logger.info("init: nothing written")
        raise typer.Exit(1)
    plan.apply()
    logger.info("init: done. Run 'rulepack lint' to check your project.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """`rulepack init`: scaffold the rules-as-checks layout in any repo.

    It shows every file it would write and waits for confirmation.
    """
    exit_code = 0
    try:
        app(args=argv, prog_name="rulepack init", standalone_mode=True)
    except SystemExit as error:
        exit_code = int(error.code or 0)
    return exit_code
