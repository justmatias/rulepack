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
import tempfile
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import ClassVar, TextIO
from urllib.parse import unquote

import yaml
from pydantic import Field, ValidationError

from rulepack.config import ConfigError, ResolvedConfig, StrictModel, resolve_config
from rulepack.packs.manifest import MANIFEST_FILE_NAME
from rulepack.packs.sources import load_packs
from rulepack.sgconfig import list_rule_yaml

from .changed_files import (
    ChangedFilesError,
    list_changed_files,
    read_blobs,
    read_staged_blobs,
)
from .merged_sgconfig import open_sgconfig
from .sarif import EMPTY_SARIF_DOCUMENT, SarifLog, write_sarif_report
from .source_packs import check_source_packs

logger = logging.getLogger(__name__)

NOTE_LIMIT = 240


class Mode(StrEnum):
    FULL = "full"
    CHANGED = "changed"
    FILES = "files"


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"
    JSON_DETAILS = "json-details"


class LintError(Exception):
    pass


class ScanFinding(StrictModel):
    file: str | None
    line: int
    rule: str | None
    severity: str | None
    message: str | None
    column: int | None = Field(
        default=None, description="One-based start column, in Unicode code points."
    )
    end_line: int | None = Field(default=None, description="One-based end line.")
    end_column: int | None = Field(
        default=None, description="One-based exclusive end column, in code points."
    )
    note: str | None = Field(
        default=None, description="The rule author's note, flattened and capped."
    )

    # `--json` leaves these out, so its findings keep their original keys.
    DETAIL_FIELDS: ClassVar[frozenset[str]] = frozenset({
        "column",
        "end_line",
        "end_column",
        "note",
    })


class StepResult(StrictModel):
    ok: bool
    skipped: str | None = None
    findings: list[ScanFinding | str] = Field(default_factory=list)


class LintRun(StrictModel):
    """What one `rulepack lint` invocation scans and how it reports."""

    config: ResolvedConfig
    mode: Mode = Mode.FULL
    files: list[Path] = Field(default_factory=list)
    staged_blobs: dict[Path, str] = Field(default_factory=dict)
    output: OutputFormat = OutputFormat.TEXT
    sarif_path: Path | None = Field(
        default=None, description="Where the scan writes its native SARIF report."
    )
    # The ast-grep config to run; None when there are no checks to run.
    sgconfig: Path | None = None

    @property
    def json_output(self) -> bool:
        return self.output != OutputFormat.TEXT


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
    data = yaml.safe_load(sgconfig.read_text(encoding="utf-8")) or {}
    test_directories = [
        sgconfig.parent / entry["testDir"]
        for entry in data.get("testConfigs") or []
        if isinstance(entry, dict) and entry.get("testDir")
    ]
    return any(
        list_rule_yaml(directory)
        for directory in test_directories
        if directory.is_dir()
    )


def run_test_step(run: LintRun) -> StepResult:
    sgconfig = run.sgconfig
    if sgconfig is None:
        return StepResult(ok=True, skipped=describe_missing_local_checks(run))
    if not has_rule_tests(sgconfig):
        return StepResult(ok=True, skipped="the sgconfig has no rule tests")
    completed = run_tool(
        [find_tool("ast-grep"), "test", "-c", str(sgconfig), "--skip-snapshot-tests"],
        run.config.root,
        capture_output=run.json_output,
    )
    return build_step_result(completed)


def flatten_note(note: str) -> str | None:
    """A pack-authored note as one line of printable text, at most NOTE_LIMIT long."""
    printable = "".join(char if char.isprintable() else " " for char in note)
    return " ".join(printable.split())[:NOTE_LIMIT].rstrip() or None


def parse_scan_finding(line: str) -> ScanFinding:
    """One ast-grep JSON match, with its zero-based range made one-based."""
    match = json.loads(line)
    start, end = match["range"]["start"], match["range"]["end"]
    note = match.get("note")
    return ScanFinding(
        file=match.get("file"),
        line=start["line"] + 1,
        rule=match.get("ruleId"),
        severity=match.get("severity"),
        message=match.get("message"),
        column=start["column"] + 1,
        end_line=end["line"] + 1,
        end_column=end["column"] + 1,
        note=flatten_note(note) if note else None,
    )


def list_relative_fixtures(config: ResolvedConfig) -> list[str]:
    return [
        Path(os.path.relpath(path, config.root)).as_posix()
        for path in config.values.fixtures.invalid
    ]


def build_scan_arguments(run: LintRun) -> list[str]:
    if run.mode == Mode.FULL:
        # A leading slash anchors a fixture to the root, so it hides no namesake.
        fixture_globs = [
            f"/{fixture}" for fixture in list_relative_fixtures(run.config)
        ]
        excludes = ("/.git", *run.config.values.scan.exclude, *fixture_globs)
        return [
            "--no-ignore",
            "hidden",
            *[argument for glob in excludes for argument in ("--globs", f"!{glob}")],
            ".",
        ]
    return ["--", *[os.path.relpath(path, run.config.root) for path in run.files]]


def write_staged_snapshot(run: LintRun, directory: Path) -> Path:
    git_root = run.config.git_root
    assert git_root is not None
    contents = read_blobs(git_root, [run.staged_blobs[path] for path in run.files])
    for path, content in zip(run.files, contents, strict=True):
        target = directory / path.relative_to(git_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    scan_root = directory / run.config.root.relative_to(git_root)
    scan_root.mkdir(parents=True, exist_ok=True)
    return scan_root


def parse_sarif_finding(result: dict) -> ScanFinding:
    """One native SARIF result, with its percent-encoded URI decoded."""
    locations = result.get("locations") or [{}]
    location = locations[0].get("physicalLocation", {})
    uri = location.get("artifactLocation", {}).get("uri")
    return ScanFinding(
        file=None if uri is None else unquote(uri),
        line=location.get("region", {}).get("startLine", 0),
        rule=result.get("ruleId"),
        severity=result.get("level"),
        message=result.get("message", {}).get("text"),
    )


def build_sarif_step_result(
    completed: subprocess.CompletedProcess, sarif_path: Path
) -> StepResult:
    """Fail on an engine error or on any native result, at every severity."""
    write_to_stream(sys.stderr, completed.stderr)
    try:
        runs = SarifLog.model_validate_json(completed.stdout).runs
    except ValidationError:
        runs = None
    findings = [
        parse_sarif_finding(result) for run in runs or [] for result in run.results
    ]
    # ast-grep exits 1 with results for error-level findings. Any other nonzero exit,
    # exit 1 without results, or a report that is not SARIF is an engine error.
    reported_findings_only = completed.returncode == 0 or (
        completed.returncode == 1 and bool(findings)
    )
    if runs is None or not reported_findings_only:
        message = "ast-grep wrote no valid SARIF 2.1.0 report"
        logger.error("lint: scan: %s", message)
        errors = [line for line in completed.stderr.splitlines() if line.strip()]
        return StepResult(ok=False, findings=[*errors, message])
    write_sarif_report(sarif_path, completed.stdout)
    for finding in findings:
        logger.error(
            "lint: scan: %s:%s: %s[%s] %s",
            finding.file,
            finding.line,
            finding.severity,
            finding.rule,
            finding.message,
        )
    return StepResult(ok=not findings, findings=[*findings])


def skip_scan_step(run: LintRun, reason: str) -> StepResult:
    """Skip the scan, still leaving an empty report for the CI upload."""
    if run.sarif_path is not None:
        write_sarif_report(run.sarif_path, EMPTY_SARIF_DOCUMENT)
    return StepResult(ok=True, skipped=reason)


def run_scan_step(run: LintRun) -> StepResult:
    if run.mode != Mode.FULL and not run.files:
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
        completed = run_tool(
            [*command, *build_scan_arguments(run)],
            scan_root,
            capture_output=True,
        )
    if run.sarif_path is not None:
        return build_sarif_step_result(completed, run.sarif_path)
    ok = completed.returncode == 0 and not completed.stdout.strip()
    if not run.json_output:
        write_scan_diagnostics(completed)
        return StepResult(ok=ok)
    findings: list[ScanFinding | str] = [
        parse_scan_finding(line) for line in completed.stdout.split("\n") if line
    ]
    if completed.returncode and not findings:
        findings = [*collect_output_lines(completed)]
    return StepResult(ok=ok, findings=findings)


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
    completed = run_tool([*command, *fixtures], run.config.root, capture_output=True)
    if completed.returncode and not completed.stdout.strip():
        findings = collect_output_lines(completed)
    else:
        matched_paths = [
            (run.config.root / finding.file).resolve()
            for line in completed.stdout.splitlines()
            if line.strip() and (finding := parse_scan_finding(line)).file is not None
        ]
        unmatched = []
        for fixture in fixtures:
            fixture_path = (run.config.root / fixture).resolve()
            if not any(path.is_relative_to(fixture_path) for path in matched_paths):
                unmatched.append(fixture)
        if not unmatched:
            return StepResult(ok=True)
        findings = [f"no check fired on the invalid fixtures: {', '.join(unmatched)}"]
    for message in findings:
        logger.error("lint: fixtures: %s", message)
    return StepResult(ok=False, findings=[*findings])


def run_packs_step(run: LintRun) -> StepResult:
    if not (run.config.root / MANIFEST_FILE_NAME).is_file():
        return StepResult(ok=True, skipped=f"no {MANIFEST_FILE_NAME}")
    errors = check_source_packs(
        run.config.root,
        require_examples=run.config.values.source_lint.require_examples,
    )
    for error in errors:
        logger.error("lint: packs: %s", error)
    return StepResult(ok=not errors, findings=[*errors])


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


def matches_scan_config(path: Path, config: ResolvedConfig) -> bool:
    extensions = config.values.scan.extensions
    if extensions is not None and path.suffix not in extensions:
        return False
    root = config.root.resolve()
    if any(
        path.is_relative_to(fixture.resolve())
        for fixture in config.values.fixtures.invalid
    ):
        return False
    if not path.is_relative_to(root):
        return True
    relative = path.relative_to(root).as_posix()
    return not any(
        fnmatch.fnmatch(relative, pattern) for pattern in config.values.scan.exclude
    )


def select_files(config: ResolvedConfig, paths: list[Path]) -> list[Path]:
    """The given files that exist, have a scanned extension and are not excluded."""
    files = {path.resolve() for path in paths}
    return sorted(
        path for path in files if path.is_file() and matches_scan_config(path, config)
    )


def build_run(arguments: argparse.Namespace, start: Path | None = None) -> LintRun:
    config = resolve_config(start=start)
    if arguments.files is not None:
        return LintRun(
            config=config,
            mode=Mode.FILES,
            files=select_files(config, [Path(name) for name in arguments.files]),
            output=arguments.output,
        )
    if not arguments.changed:
        return LintRun(config=config, output=arguments.output)
    if config.git_root is None:
        raise LintError("--changed needs a git repository")
    if arguments.staged:
        staged_blobs = {
            path: object_id
            for path, object_id in read_staged_blobs(config.git_root).items()
            if matches_scan_config(path, config)
        }
        return LintRun(
            config=config,
            mode=Mode.CHANGED,
            files=sorted(staged_blobs),
            staged_blobs=staged_blobs,
            output=arguments.output,
        )
    changed = list_changed_files(
        config.git_root,
        base_ref=arguments.base_ref,
        default_base_ref=config.values.changed.base_ref,
    )
    return LintRun(
        config=config,
        mode=Mode.CHANGED,
        files=select_files(config, changed),
        output=arguments.output,
    )


def report(results: dict[str, StepResult], output: OutputFormat) -> None:
    for name, result in results.items():
        if result.skipped:
            logger.info("lint: %s skipped (%s)", name, result.skipped)
        elif result.ok:
            logger.info("lint: %s OK", name)
        else:
            logger.error("lint: %s FAILED", name)
    if output == OutputFormat.TEXT:
        return
    hidden_fields = (
        {"findings": {"__all__": set(ScanFinding.DETAIL_FIELDS)}}
        if output == OutputFormat.JSON
        else None
    )
    serialized = {
        name: result.model_dump(exclude=hidden_fields)
        for name, result in results.items()
    }
    sys.stdout.write(json.dumps(serialized, indent=2) + "\n")


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rulepack lint",
        description=(
            "Run every check in order: the ast-grep rule tests, the ast-grep scan, "
            "a scan of the invalid fixtures, then the repo's own packs.toml. All "
            "steps run; the exit code is 1 if any failed. Scan findings fail "
            "lint at every severity."
        ),
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--changed",
        action="store_true",
        help="Scan only the files changed against the base ref.",
    )
    selection.add_argument(
        "--files",
        nargs="+",
        metavar="FILE",
        help="Scan exactly these files (for pre-commit).",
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
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument(
        f"--{OutputFormat.JSON}",
        dest="output",
        action="store_const",
        const=OutputFormat.JSON,
        default=OutputFormat.TEXT,
        help="Print {step: {ok, skipped, findings}} as JSON.",
    )
    formats.add_argument(
        f"--{OutputFormat.JSON_DETAILS}",
        dest="output",
        action="store_const",
        const=OutputFormat.JSON_DETAILS,
        help="Print JSON with scan ranges and bounded rule notes.",
    )
    parser.add_argument(
        "--sarif",
        type=Path,
        metavar="FILE",
        help=(
            "Write the scan's native SARIF 2.1.0 report to FILE. Any result still "
            "fails lint, at every severity."
        ),
    )
    arguments = parser.parse_args(argv)
    if (arguments.base_ref or arguments.staged) and not arguments.changed:
        parser.error("--base-ref and --staged need --changed")
    if arguments.sarif and "scan" not in select_steps(arguments.only, arguments.skip):
        parser.error("--sarif needs the scan step")
    # SARIF has no rule notes and reports hint and info both as note.
    if arguments.sarif and arguments.output != OutputFormat.TEXT:
        parser.error("--sarif can't be combined with --json or --json-details")
    return arguments


def main(
    argv: list[str] | None = None,
    *,
    start: Path | None = None,
    user_rules: Path | None = None,
) -> int:
    arguments = parse_arguments(argv)
    if arguments.sarif:
        # A run that fails before the scan must not leave an old report to upload.
        arguments.sarif.unlink(missing_ok=True)
    try:
        run = build_run(arguments, start).model_copy(
            update={"sarif_path": arguments.sarif}
        )
        steps = select_steps(arguments.only, arguments.skip)
        with contextlib.ExitStack() as stack:
            if {"test", "scan", "fixtures"} & set(steps):
                sgconfig = stack.enter_context(
                    open_sgconfig(
                        run.config,
                        load_packs(run.config),
                        include_tests="test" in steps,
                        user_rules=user_rules,
                    )
                )
                run = run.model_copy(update={"sgconfig": sgconfig})
            results = {name: run_step(name, run) for name in steps}
    except (LintError, ConfigError, ChangedFilesError, yaml.YAMLError) as error:
        logger.error("rulepack lint: %s", error)
        return 2
    report(results, run.output)
    return 0 if all(result.ok for result in results.values()) else 1
