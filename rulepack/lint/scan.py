import contextlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from rulepack.config import resolve_config
from rulepack.engine import (
    EMPTY_SARIF_DOCUMENT,
    parse_json_stream,
    run_scan,
    write_sarif_report,
)
from rulepack.rules import open_lint_sgconfig
from rulepack.utils import measure_phase

from .changed_files import read_blobs
from .models import LintRun, StepResult
from .sarif import (
    finish_sarif_scan,
    remove_stale_sarif_report,
    validate_sarif_destination,
)
from .steps import (
    describe_missing_local_checks,
    list_relative_fixtures,
    run_step,
    write_to_stream,
)
from .verdict import judge_scan

LITERAL_GLOB_CHARACTERS = str.maketrans({char: f"[{char}]" for char in "*?[]{}"})


def write_scan_diagnostics(completed: subprocess.CompletedProcess[str]) -> None:
    write_to_stream(sys.stdout, completed.stdout)
    write_to_stream(sys.stderr, completed.stderr)


def build_scan_excludes(run: LintRun) -> tuple[str, ...]:
    # A leading slash anchors a fixture to the root, so it hides no namesake.
    fixture_globs = [
        f"/{fixture.translate(LITERAL_GLOB_CHARACTERS)}"
        for fixture in list_relative_fixtures(run.config)
    ]
    return ("/.git", *run.config.values.scan.exclude, *fixture_globs)


def write_staged_snapshot(run: LintRun, directory: Path) -> Path:
    git_root = run.config.git_root
    assert git_root is not None
    contents = read_blobs(git_root, list(run.selection.staged_blobs.values()))
    for path, content in zip(run.selection.staged_blobs, contents, strict=True):
        target = directory / path.relative_to(git_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    scan_root = directory / run.config.root.relative_to(git_root)
    scan_root.mkdir(parents=True, exist_ok=True)
    return scan_root


def skip_scan_step(run: LintRun, reason: str) -> StepResult:
    """Skip the scan, still leaving an empty report for the CI upload."""
    if run.sarif_path is not None:
        write_sarif_report(run.sarif_path, EMPTY_SARIF_DOCUMENT)
    return StepResult(ok=True, skipped=reason)


def run_scan_step(run: LintRun) -> StepResult:
    if run.selection.files is not None and not run.selection.files:
        return skip_scan_step(run, "no changed files to scan")
    sgconfig = run.sgconfig
    if sgconfig is None:
        return skip_scan_step(run, describe_missing_local_checks(run))
    files = run.selection.files
    relative_files = (
        [os.path.relpath(path, run.config.root) for path in files]
        if files is not None
        else None
    )
    with contextlib.ExitStack() as stack:
        scan_root = run.config.root
        if run.selection.staged_blobs:
            directory = stack.enter_context(tempfile.TemporaryDirectory())
            scan_root = write_staged_snapshot(run, Path(directory))
        with measure_phase("engine"):
            completed = run_scan(
                root=scan_root,
                sgconfig=sgconfig,
                files=relative_files,
                excludes=build_scan_excludes(run) if files is None else (),
                output="sarif"
                if run.sarif_path
                else "json"
                if run.json_output
                else "text",
            )
    if run.sarif_path is not None:
        return finish_sarif_scan(completed, run.sarif_path)
    if run.json_output:
        return judge_scan(parse_json_stream(completed))
    write_scan_diagnostics(completed)
    return StepResult(ok=completed.returncode == 0 and not completed.stdout.strip())


def run_lint_scan(run: LintRun, *, user_rules: Path | None = None) -> StepResult:
    """Open the merged ast-grep config for `run` and execute its scan step."""
    if run.sarif_path is not None:
        validate_sarif_destination(
            destination=run.sarif_path, run=run, user_rules=user_rules
        )
        remove_stale_sarif_report(run.sarif_path)
    with open_lint_sgconfig(
        config=run.config, include_tests=False, user_rules=user_rules
    ) as opened:
        return run_step(
            command="lint",
            name="scan",
            run=run.model_copy(update={"sgconfig": opened.path}),
            action=run_scan_step,
        )


def lint_project(*, start: Path | None = None) -> StepResult:
    """Resolve config from `start` and run a default project lint scan."""
    with measure_phase("config"):
        config = resolve_config(start=start)
    return run_lint_scan(LintRun(config=config))
