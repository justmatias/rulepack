import contextlib
import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

import yaml

from rulepack.config import ConfigError, ResolvedConfig, resolve_config
from rulepack.engine import (
    EMPTY_SARIF_DOCUMENT,
    INVALID_SARIF_MESSAGE,
    EngineError,
    ToolNotFoundError,
    collect_output_lines,
    find_tool,
    parse_json_stream,
    parse_sarif,
    run_tool,
    write_sarif_report,
)
from rulepack.packs import MANIFEST_FILE_NAME
from rulepack.sgconfig import list_rule_yaml, read_sgconfig
from rulepack.utils import measure_phase

from .changed_files import ChangedFilesError, read_blobs
from .merged_sgconfig import open_lint_sgconfig
from .models import LintError, LintRun, StepResult
from .report import report
from .source_packs import check_source_packs
from .verdict import judge_scan

logger = logging.getLogger(__name__)

LITERAL_GLOB_CHARACTERS = str.maketrans({char: f"[{char}]" for char in "*?[]{}"})


def build_step_result(completed: subprocess.CompletedProcess) -> StepResult:
    ok = completed.returncode == 0
    return StepResult(ok=ok, messages=[] if ok else collect_output_lines(completed))


def write_to_stream(stream: TextIO, output: str) -> None:
    encoding = stream.encoding or "utf-8"
    stream.write(output.encode(encoding, errors="backslashreplace").decode(encoding))


def write_scan_diagnostics(completed: subprocess.CompletedProcess) -> None:
    write_to_stream(sys.stdout, completed.stdout)
    write_to_stream(sys.stderr, completed.stderr)


def describe_missing_local_checks(run: LintRun) -> str:
    relative = os.path.relpath(run.config.values.checks_dir, run.config.root)
    return f"no local checks in {Path(relative).as_posix()}/"


def has_rule_tests(sgconfig: Path) -> bool:
    return any(
        list_rule_yaml(directory)
        for directory in read_sgconfig(sgconfig).list_test_directories()
        if directory.is_dir()
    )


def run_rule_tests_step(run: LintRun) -> StepResult:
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


def list_relative_fixtures(config: ResolvedConfig) -> list[str]:
    return [
        Path(os.path.relpath(path, config.root)).as_posix()
        for path in config.values.fixtures.invalid
    ]


def build_scan_arguments(run: LintRun) -> list[str]:
    if run.files is not None:
        return ["--", *[os.path.relpath(path, run.config.root) for path in run.files]]
    # A leading slash anchors a fixture to the root, so it hides no namesake.
    fixture_globs = [
        f"/{fixture.translate(LITERAL_GLOB_CHARACTERS)}"
        for fixture in list_relative_fixtures(run.config)
    ]
    excludes = ("/.git", *run.config.values.scan.exclude, *fixture_globs)
    return [
        "--no-ignore",
        "hidden",
        *[argument for glob in excludes for argument in ("--globs", f"!{glob}")],
        ".",
    ]


def write_staged_snapshot(run: LintRun, directory: Path) -> Path:
    git_root = run.config.git_root
    assert git_root is not None
    contents = read_blobs(git_root, list(run.staged_blobs.values()))
    for path, content in zip(run.staged_blobs, contents, strict=True):
        target = directory / path.relative_to(git_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    scan_root = directory / run.config.root.relative_to(git_root)
    scan_root.mkdir(parents=True, exist_ok=True)
    return scan_root


def finish_sarif_scan(
    completed: subprocess.CompletedProcess, sarif_path: Path
) -> StepResult:
    """Keep a valid native report; fail on an engine error or any result."""
    write_to_stream(sys.stderr, completed.stderr)
    outcome = parse_sarif(completed)
    if isinstance(outcome, EngineError):
        logger.error("lint: scan: %s", INVALID_SARIF_MESSAGE)
        return judge_scan(outcome)
    write_sarif_report(sarif_path, completed.stdout)
    for finding in outcome:
        logger.error(
            "lint: scan: %s:%s: %s[%s] %s",
            finding.file,
            finding.line,
            finding.severity,
            finding.rule,
            finding.message,
        )
    return judge_scan(outcome)


def skip_scan_step(run: LintRun, reason: str) -> StepResult:
    """Skip the scan, still leaving an empty report for the CI upload."""
    if run.sarif_path is not None:
        write_sarif_report(run.sarif_path, EMPTY_SARIF_DOCUMENT)
    return StepResult(ok=True, skipped=reason)


def run_scan_step(run: LintRun) -> StepResult:
    if run.files is not None and not run.files:
        return skip_scan_step(run, "no changed files to scan")
    sgconfig = run.sgconfig
    if sgconfig is None:
        return skip_scan_step(run, describe_missing_local_checks(run))
    command = [find_tool("ast-grep"), "scan", "-c", str(sgconfig)]
    if run.sarif_path is not None:
        command.extend(["--format", "sarif"])
    elif run.json_output:
        command.append("--json=stream")
    with contextlib.ExitStack() as stack:
        scan_root = run.config.root
        if run.staged_blobs:
            directory = stack.enter_context(tempfile.TemporaryDirectory())
            scan_root = write_staged_snapshot(run, Path(directory))
        scan_command = [*command, *build_scan_arguments(run)]
        with measure_phase("engine"):
            completed = run_tool(
                command=scan_command,
                root=scan_root,
                capture_output=True,
            )
    if run.sarif_path is not None:
        return finish_sarif_scan(completed, run.sarif_path)
    if run.json_output:
        return judge_scan(parse_json_stream(completed))
    write_scan_diagnostics(completed)
    return StepResult(ok=completed.returncode == 0 and not completed.stdout.strip())


def run_fixtures_step(run: LintRun) -> StepResult:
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


def run_packs_step(run: LintRun) -> StepResult:
    if not (run.config.root / MANIFEST_FILE_NAME).is_file():
        return StepResult(ok=True, skipped=f"no {MANIFEST_FILE_NAME}")
    errors = check_source_packs(
        run.config.root,
        require_examples=run.config.values.source_lint.require_examples,
    )
    for error in errors:
        logger.error("test: packs: %s", error)
    return StepResult(ok=not errors, messages=errors)


STEP_FUNCTIONS: dict[str, Callable[[LintRun], StepResult]] = {
    "scan": run_scan_step,
    "rules": run_rule_tests_step,
    "fixtures": run_fixtures_step,
    "packs": run_packs_step,
}
# The steps of `rulepack test`, which checks the checks; lint runs only the scan.
TEST_STEPS = ("rules", "fixtures", "packs")


def run_step(*, command: str, name: str, run: LintRun) -> StepResult:
    logger.info("%s: running %s", command, name)
    try:
        return STEP_FUNCTIONS[name](run)
    except (LintError, ConfigError, ToolNotFoundError) as error:
        logger.error("%s: %s: %s", command, name, error)
        return StepResult(ok=False, messages=[str(error)])


def select_test_steps(only: list[str] | None, skip: list[str] | None) -> list[str]:
    return [
        step
        for step in TEST_STEPS
        if (not only or step in only) and step not in (skip or [])
    ]


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> StepResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    with open_lint_sgconfig(
        config=run.config, include_tests=False, user_rules=user_rules
    ) as opened:
        return run_step(
            command="lint",
            name="scan",
            run=run.model_copy(update={"sgconfig": opened.path}),
        )


def run_lint_command(
    build_run: Callable[[], LintRun], *, user_rules: Path | None = None
) -> int:
    """Build and run a lint scan, report its outcome, and return the CLI exit code."""
    try:
        run = build_run()
        scan = run_lint_scan(run, user_rules=user_rules)
    except (LintError, ConfigError, ChangedFilesError, yaml.YAMLError) as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report(command="lint", results={"scan": scan}, output=run.output)
    return 0 if scan.ok else 1


def lint_project(*, start: Path | None = None) -> int:
    """Resolve config from `start` and run a default project lint scan."""

    def build() -> LintRun:
        with measure_phase("config"):
            return LintRun(config=resolve_config(start=start))

    return run_lint_command(build)
