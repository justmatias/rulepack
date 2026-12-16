import contextlib
import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

from rulepack.config import resolve_config
from rulepack.engine import (
    EngineError,
    collect_output_lines,
    find_tool,
    parse_json_stream,
    run_tool,
)
from rulepack.lint import (
    LintError,
    OutputFormat,
    StepResult,
    StepRun,
    describe_missing_local_checks,
    list_relative_fixtures,
    run_step,
)
from rulepack.packs import MANIFEST_FILE_NAME
from rulepack.rules import open_lint_sgconfig
from rulepack.sgconfig import list_rule_yaml, read_sgconfig
from rulepack.utils import measure_phase

from .source_packs import check_source_packs

logger = logging.getLogger(__name__)


def build_step_result(completed: subprocess.CompletedProcess[str]) -> StepResult:
    ok = completed.returncode == 0
    return StepResult(ok=ok, messages=[] if ok else collect_output_lines(completed))


def has_rule_tests(sgconfig: Path) -> bool:
    return any(
        list_rule_yaml(directory)
        for directory in read_sgconfig(sgconfig).list_test_directories()
        if directory.is_dir()
    )


def run_rule_tests_step(run: StepRun) -> StepResult:
    sgconfig = run.sgconfig
    if sgconfig is None:
        return StepResult(ok=True, skipped=describe_missing_local_checks(run))
    if not has_rule_tests(sgconfig):
        return StepResult(ok=True, skipped="the sgconfig has no rule tests")
    completed = run_tool(
        command=[
            find_tool("ast-grep"),
            "test",
            "-c",
            str(sgconfig),
            "--skip-snapshot-tests",
        ],
        root=run.config.root,
        capture_output=run.json_output,
    )
    return build_step_result(completed)


def run_fixtures_step(run: StepRun) -> StepResult:
    """Require at least one finding under each declared fixture path."""
    fixtures = list_relative_fixtures(run.config)
    if not fixtures:
        return StepResult(ok=True, skipped="no [fixtures].invalid paths")
    if missing := [
        fixture for fixture in fixtures if not (run.config.root / fixture).exists()
    ]:
        raise LintError(f"[fixtures].invalid paths not found: {', '.join(missing)}")
    sgconfig = run.sgconfig
    if sgconfig is None:
        raise LintError(
            f"no check can fire on the invalid fixtures: "
            f"{describe_missing_local_checks(run)} and no selected packs"
        )
    command = [find_tool("ast-grep"), "scan", "-c", str(sgconfig), "--json=stream"]
    completed = run_tool(
        command=[*command, "--", *fixtures], root=run.config.root, capture_output=True
    )
    outcome = parse_json_stream(completed)
    if isinstance(outcome, EngineError):
        messages = outcome.messages
    else:
        matched_paths = [
            (run.config.root / finding.file).resolve()
            for finding in outcome
            if finding.file is not None
        ]
        unmatched = []
        for fixture in fixtures:
            fixture_path = (run.config.root / fixture).resolve()
            if not any(path.is_relative_to(fixture_path) for path in matched_paths):
                unmatched.append(fixture)
        if not unmatched:
            return StepResult(ok=True)
        messages = [f"no check fired on the invalid fixtures: {', '.join(unmatched)}"]
    for message in messages:
        logger.error("test: fixtures: %s", message)
    return StepResult(ok=False, messages=messages)


def run_packs_step(run: StepRun) -> StepResult:
    if not (run.config.root / MANIFEST_FILE_NAME).is_file():
        return StepResult(ok=True, skipped=f"no {MANIFEST_FILE_NAME}")
    errors = check_source_packs(
        run.config.root,
        require_examples=run.config.values.source_lint.require_examples,
    )
    for error in errors:
        logger.error("test: packs: %s", error)
    return StepResult(ok=not errors, messages=errors)


VERIFY_STEPS: dict[str, Callable[[StepRun], StepResult]] = {
    "rules": run_rule_tests_step,
    "fixtures": run_fixtures_step,
    "packs": run_packs_step,
}
TEST_STEPS = tuple(VERIFY_STEPS)


def select_test_steps(only: list[str] | None, skip: list[str] | None) -> list[str]:
    steps = [
        step
        for step in TEST_STEPS
        if (not only or step in only) and step not in (skip or [])
    ]
    if steps:
        return steps
    names = ", ".join(TEST_STEPS)
    raise LintError(
        f"no test step selected; --only and --skip must leave at least one of: {names}"
    )


def verify_project(
    *,
    only: list[str] | None = None,
    skip: list[str] | None = None,
    output: OutputFormat = OutputFormat.TEXT,
    start: Path | None = None,
) -> dict[str, StepResult]:
    """Run the selected verification steps and return each step's result."""
    steps = select_test_steps(only, skip)
    with measure_phase("config"):
        config = resolve_config(start=start)
    run = StepRun(config=config, output=output)
    with contextlib.ExitStack() as stack:
        if {"rules", "fixtures"} & set(steps):
            opened = stack.enter_context(
                open_lint_sgconfig(config=config, include_tests="rules" in steps)
            )
            run = run.model_copy(update={"sgconfig": opened.path})
        return {
            name: run_step(
                command="test", name=name, run=run, action=VERIFY_STEPS[name]
            )
            for name in steps
        }
