import argparse
import contextlib
import fnmatch
import json
import logging
import os
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from rulepack.config import ConfigError, ResolvedConfig, StrictModel, resolve_config
from rulepack.packs.manifest import MANIFEST_FILE_NAME
from rulepack.packs.sources import load_packs

from .changed_files import ChangedFilesError, list_changed_files
from .merged_sgconfig import write_merged_sgconfig
from .source_packs import check_source_packs

logger = logging.getLogger(__name__)

Mode = Literal["full", "changed", "files"]


class LintError(Exception):
    pass


class ScanFinding(StrictModel):
    file: str | None
    line: int
    rule: str | None
    severity: str | None
    message: str | None


class StepResult(StrictModel):
    ok: bool
    skipped: str | None = None
    findings: list[ScanFinding | str] = Field(default_factory=list)


class LintRun(StrictModel):
    """What one `rulepack lint` invocation scans and how it reports."""

    config: ResolvedConfig
    mode: Mode = "full"
    files: list[Path] = Field(default_factory=list)
    json_output: bool = False
    # The temporary sgconfig that adds the selected packs' checks, when any are.
    merged_sgconfig: Path | None = None


def find_tool(name: str) -> str:
    """The tool installed with rulepack wins over whatever is on PATH."""
    directories = [Path(sysconfig.get_path("scripts")), Path(sys.executable).parent]
    for directory in directories:
        for candidate in (directory / name, directory / f"{name}.exe"):
            if candidate.is_file():
                return str(candidate)
    if found := shutil.which(name):
        return found
    raise LintError(
        f"'{name}' was not found next to {sys.executable} or on PATH; "
        "reinstall rulepack (uv tool install --editable <checkout>)"
    )


def run_tool(
    command: list[str], root: Path, *, capture_output: bool
) -> subprocess.CompletedProcess:
    logger.debug("lint: %s", " ".join(command))
    return subprocess.run(
        command,
        cwd=root,
        capture_output=capture_output,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def collect_output_lines(completed: subprocess.CompletedProcess) -> list[str]:
    return [
        line
        for line in f"{completed.stdout or ''}{completed.stderr or ''}".splitlines()
        if line.strip()
    ]


def build_step_result(completed: subprocess.CompletedProcess) -> StepResult:
    ok = completed.returncode == 0
    return StepResult(ok=ok, findings=[] if ok else [*collect_output_lines(completed)])


def find_sgconfig(run: LintRun) -> Path | None:
    """The repo's ast-grep config, or None when it keeps no checks of its own.

    Only the default path may be missing: a repo that sets `sgconfig` expects it.
    """
    if run.merged_sgconfig is not None:
        return run.merged_sgconfig
    path = run.config.values.sgconfig
    if path.is_file():
        return path
    if run.config.sources["sgconfig"] == "default":
        return None
    raise LintError(f"no ast-grep config at {path} (set sgconfig in .rulepack.toml)")


def describe_missing_local_checks(run: LintRun) -> str:
    relative = os.path.relpath(run.config.values.sgconfig, run.config.root)
    return f"no local checks at {Path(relative).as_posix()}"


def has_rule_tests(sgconfig: Path) -> bool:
    data = yaml.safe_load(sgconfig.read_text(encoding="utf-8")) or {}
    test_directories = [
        sgconfig.parent / entry["testDir"]
        for entry in data.get("testConfigs") or []
        if isinstance(entry, dict) and entry.get("testDir")
    ]
    return any(
        any(directory.glob("*.y*ml"))
        for directory in test_directories
        if directory.is_dir()
    )


def run_test_step(run: LintRun) -> StepResult:
    sgconfig = find_sgconfig(run)
    if sgconfig is None:
        return StepResult(ok=True, skipped=describe_missing_local_checks(run))
    if not has_rule_tests(sgconfig):
        return StepResult(ok=True, skipped="the sgconfig has no rule tests")
    command = [find_tool("ast-grep"), "test", "-c", str(sgconfig)]
    completed = run_tool(
        [*command, "--skip-snapshot-tests"],
        run.config.root,
        capture_output=run.json_output,
    )
    return build_step_result(completed)


def parse_scan_finding(line: str) -> ScanFinding:
    match = json.loads(line)
    return ScanFinding(
        file=match.get("file"),
        line=match.get("range", {}).get("start", {}).get("line", 0) + 1,
        rule=match.get("ruleId"),
        severity=match.get("severity"),
        message=match.get("message"),
    )


def list_relative_fixtures(config: ResolvedConfig) -> list[str]:
    return [
        Path(os.path.relpath(path, config.root)).as_posix()
        for path in config.values.fixtures.invalid
    ]


def build_scan_arguments(run: LintRun) -> list[str]:
    if run.mode == "full":
        # A leading slash anchors a fixture to the root, so it hides no namesake.
        fixture_globs = [
            f"/{fixture}" for fixture in list_relative_fixtures(run.config)
        ]
        excludes = [
            f"!{pattern}"
            for pattern in (*run.config.values.scan.exclude, *fixture_globs)
        ]
        return [argument for glob in excludes for argument in ("--globs", glob)] + ["."]
    return [
        "--error",
        *[os.path.relpath(path, run.config.root) for path in run.files],
    ]


def run_scan_step(run: LintRun) -> StepResult:
    if run.mode != "full" and not run.files:
        return StepResult(ok=True, skipped="no changed files to scan")
    sgconfig = find_sgconfig(run)
    if sgconfig is None:
        return StepResult(ok=True, skipped=describe_missing_local_checks(run))
    command = [find_tool("ast-grep"), "scan", "-c", str(sgconfig)]
    if run.json_output:
        command.append("--json=stream")
    completed = run_tool(
        [*command, *build_scan_arguments(run)],
        run.config.root,
        capture_output=run.json_output,
    )
    if not run.json_output:
        return build_step_result(completed)
    findings: list[ScanFinding | str] = [
        parse_scan_finding(line) for line in completed.stdout.splitlines() if line
    ]
    if completed.returncode and not findings:
        findings = [*collect_output_lines(completed)]
    return StepResult(ok=completed.returncode == 0, findings=findings)


def run_fixtures_step(run: LintRun) -> StepResult:
    """Scan the invalid fixtures, which must break at least one check."""
    if not run.config.values.fixtures.invalid:
        return StepResult(ok=True, skipped="no [fixtures].invalid paths")
    fixtures = list_relative_fixtures(run.config)
    if missing := [
        fixture for fixture in fixtures if not (run.config.root / fixture).exists()
    ]:
        raise LintError(f"[fixtures].invalid paths not found: {', '.join(missing)}")
    sgconfig = find_sgconfig(run)
    if sgconfig is None:
        raise LintError(
            f"no check can fire on the invalid fixtures: "
            f"{describe_missing_local_checks(run)} and no selected packs"
        )
    command = [find_tool("ast-grep"), "scan", "-c", str(sgconfig), "--json=stream"]
    completed = run_tool([*command, *fixtures], run.config.root, capture_output=True)
    if completed.stdout.strip():
        return StepResult(ok=True)
    findings = (
        collect_output_lines(completed)
        if completed.returncode
        else [f"no check fired on the invalid fixtures: {', '.join(fixtures)}"]
    )
    for finding in findings:
        logger.error("lint: fixtures: %s", finding)
    return StepResult(ok=False, findings=[*findings])


def run_packs_step(run: LintRun) -> StepResult:
    if not (run.config.root / MANIFEST_FILE_NAME).is_file():
        return StepResult(ok=True, skipped=f"no {MANIFEST_FILE_NAME}")
    source_packs = check_source_packs(run.config.root)
    for error in source_packs.errors:
        logger.error("lint: packs: %s", error)
    for warning in source_packs.warnings:
        logger.warning("lint: packs: warning: %s", warning)
    return StepResult(
        ok=not source_packs.errors,
        findings=[
            *source_packs.errors,
            *(f"warning: {warning}" for warning in source_packs.warnings),
        ],
    )


STEP_FUNCTIONS: dict[str, Callable[[LintRun], StepResult]] = {
    "test": run_test_step,
    "scan": run_scan_step,
    "fixtures": run_fixtures_step,
    "packs": run_packs_step,
}
STEPS = tuple(STEP_FUNCTIONS)


def run_step(name: str, run: LintRun) -> StepResult:
    logger.info("lint: running %s", name)
    try:
        return STEP_FUNCTIONS[name](run)
    except (LintError, ConfigError) as error:
        logger.error("lint: %s: %s", name, error)
        return StepResult(ok=False, findings=[str(error)])


def select_steps(only: list[str] | None, skip: list[str] | None) -> list[str]:
    return [
        step
        for step in STEPS
        if (not only or step in only) and step not in (skip or [])
    ]


def is_excluded(path: Path, config: ResolvedConfig) -> bool:
    """Whether the path matches a `[scan].exclude` glob or is an invalid fixture."""
    root = config.root.resolve()
    if any(
        path.is_relative_to(fixture.resolve())
        for fixture in config.values.fixtures.invalid
    ):
        return True
    if not path.is_relative_to(root):
        return False
    relative = path.relative_to(root).as_posix()
    return any(
        fnmatch.fnmatch(relative, pattern) for pattern in config.values.scan.exclude
    )


def select_files(config: ResolvedConfig, paths: list[Path]) -> list[Path]:
    """The given files that exist, have a scanned extension and are not excluded."""
    extensions = config.values.scan.extensions
    files = {path.resolve() for path in paths}
    return sorted(
        path
        for path in files
        if path.is_file()
        and path.suffix in extensions
        and not is_excluded(path, config)
    )


def build_run(arguments: argparse.Namespace, start: Path | None = None) -> LintRun:
    config = resolve_config(start=start)
    if arguments.files is not None:
        return LintRun(
            config=config,
            mode="files",
            files=select_files(config, [Path(name) for name in arguments.files]),
            json_output=arguments.json,
        )
    if not arguments.changed:
        return LintRun(config=config, json_output=arguments.json)
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    changed = list_changed_files(
        config.git_root,
        base_ref=arguments.base_ref,
        default_base_ref=config.values.changed.base_ref,
        staged=arguments.staged,
        extensions=config.values.scan.extensions,
    )
    return LintRun(
        config=config,
        mode="changed",
        files=select_files(config, changed),
        json_output=arguments.json,
    )


def report(results: dict[str, StepResult], json_output: bool) -> None:
    for name, result in results.items():
        if result.skipped:
            logger.info("lint: %s skipped (%s)", name, result.skipped)
        elif result.ok:
            logger.info("lint: %s OK", name)
        else:
            logger.error("lint: %s FAILED", name)
    if json_output:
        sys.stdout.write(
            json.dumps(
                {name: result.model_dump() for name, result in results.items()},
                indent=2,
            )
            + "\n"
        )


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack lint",
        description=(
            "Run every check in order: the ast-grep rule tests, the ast-grep scan, "
            "a scan of the invalid fixtures, then the repo's own packs.toml. All "
            "steps run; the exit code is 1 if any failed."
        ),
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--changed",
        action="store_true",
        help=(
            "Scan only the files changed against the base ref, and fail on "
            "warnings too."
        ),
    )
    selection.add_argument(
        "--files",
        nargs="+",
        metavar="FILE",
        help="Scan exactly these files, and fail on warnings too (for pre-commit).",
    )
    parser.add_argument(
        "--base-ref",
        help="With --changed: compare against this ref (default: [changed].base_ref).",
    )
    parser.add_argument(
        "--staged", action="store_true", help="With --changed: only the staged files."
    )
    parser.add_argument("--only", nargs="+", choices=STEPS, metavar="STEP")
    parser.add_argument("--skip", nargs="+", choices=STEPS, metavar="STEP")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print {step: {ok, skipped, findings}} as JSON.",
    )
    arguments = parser.parse_args(argv)
    if (arguments.base_ref or arguments.staged) and not arguments.changed:
        parser.error("--base-ref and --staged need --changed")
    return arguments


def main(argv: list[str] | None = None, *, start: Path | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        run = build_run(arguments, start)
        steps = select_steps(arguments.only, arguments.skip)
        packs = (
            load_packs(run.config) if {"test", "scan", "fixtures"} & set(steps) else []
        )
        with contextlib.ExitStack() as stack:
            if packs:
                merged = stack.enter_context(
                    write_merged_sgconfig(
                        run.config,
                        packs,
                        local_sgconfig=find_sgconfig(run),
                        include_tests="test" in steps,
                    )
                )
                run = run.model_copy(update={"merged_sgconfig": merged})
            results = {name: run_step(name, run) for name in steps}
    except (LintError, ConfigError, ChangedFilesError, yaml.YAMLError) as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report(results, run.json_output)
    return 0 if all(result.ok for result in results.values()) else 1
