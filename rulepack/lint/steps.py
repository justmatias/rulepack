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
    find_tool,
    parse_json_stream,
    parse_sarif,
    run_tool,
    write_sarif_report,
)
from rulepack.utils import measure_phase

from .changed_files import ChangedFilesError, read_blobs
from .merged_sgconfig import open_lint_sgconfig
from .models import LintError, LintRun, StepResult
from .report import report_results
from .verdict import judge_scan

logger = logging.getLogger(__name__)

LITERAL_GLOB_CHARACTERS = str.maketrans({char: f"[{char}]" for char in "*?[]{}"})


def write_to_stream(stream: TextIO, output: str) -> None:
    encoding = stream.encoding or "utf-8"
    stream.write(output.encode(encoding, errors="backslashreplace").decode(encoding))


def write_scan_diagnostics(completed: subprocess.CompletedProcess) -> None:
    write_to_stream(sys.stdout, completed.stdout)
    write_to_stream(sys.stderr, completed.stderr)


def describe_missing_local_checks(run: LintRun) -> str:
    relative = os.path.relpath(run.config.values.checks_dir, run.config.root)
    return f"no local checks in {Path(relative).as_posix()}/"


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


def run_step(
    *,
    command: str,
    name: str,
    run: LintRun,
    action: Callable[[LintRun], StepResult],
) -> StepResult:
    logger.info("%s: running %s", command, name)
    try:
        return action(run)
    except (LintError, ConfigError, ToolNotFoundError) as error:
        logger.error("%s: %s: %s", command, name, error)
        return StepResult(ok=False, messages=[str(error)])


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> StepResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    with open_lint_sgconfig(
        config=run.config, include_tests=False, user_rules=user_rules
    ) as opened:
        return run_step(
            command="lint",
            name="scan",
            run=run.model_copy(update={"sgconfig": opened.path}),
            action=run_scan_step,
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
    report_results(command="lint", results={"scan": scan}, output=run.output)
    return 0 if scan.ok else 1


def lint_project(*, start: Path | None = None) -> int:
    """Resolve config from `start` and run a default project lint scan."""

    def build() -> LintRun:
        with measure_phase("config"):
            return LintRun(config=resolve_config(start=start))

    return run_lint_command(build)
