import sys
from pathlib import Path

from pydantic import Field

from rulepack.config import find_user_rules, resolve_config
from rulepack.engine import Finding
from rulepack.lint import LintRun, run_lint_scan, select_scan
from rulepack.utils import StrictModel, collapse_text, measure_phase

from .output import write_output, write_to_stream
from .report import log_step_messages, report_results


class UsageProblem(StrictModel):
    message: str = Field(description="Why the flags cannot be combined.")
    option: str = Field(description="The flag the usage error points at.")


class LintOptions(StrictModel):
    changed: bool = Field(default=False, description="--changed")
    files: list[Path] | None = Field(default=None, description="FILE arguments.")
    base_ref: str | None = Field(default=None, description="--base-ref")
    changed_lines_only: bool = Field(default=False, description="--changed-lines")
    personal_rules: bool = Field(default=False, description="--personal-rules")
    json_output: bool = Field(default=False, description="--json")

    def find_usage_error(self) -> UsageProblem | None:
        if self.changed and self.files is not None:
            return UsageProblem(
                message="--changed can't be combined with file paths",
                option="--changed",
            )
        if self.base_ref is not None and not self.changed:
            return UsageProblem(
                message="--base-ref needs --changed", option="--base-ref"
            )
        if self.changed_lines_only and not self.changed:
            return UsageProblem(
                message="--changed-lines needs --changed", option="--changed-lines"
            )
        return None


def build_run(options: LintOptions) -> LintRun:
    """Resolve the config and select the files the arguments ask to scan."""
    with measure_phase("config"):
        config = resolve_config()
    return LintRun(
        config=config,
        selection=select_scan(
            config=config,
            files=options.files,
            changed=options.changed,
            base_ref=options.base_ref,
        ),
        json_output=options.json_output,
        changed_lines_only=options.changed_lines_only,
    )


def format_finding(finding: Finding) -> str:
    """One line in the shape of ast-grep's `--report-style short`."""
    message = collapse_text(finding.message or "")
    return (
        f"{finding.file}:{finding.line}:{finding.column}: "
        f"{finding.severity}[{finding.rule}]: {message}\n"
    )


def write_findings(findings: list[Finding]) -> None:
    """Print one line per finding, ordered by path, line and column."""
    ordered = sorted(
        findings,
        key=lambda finding: (finding.file or "", finding.line, finding.column or 0),
    )
    write_output("".join(format_finding(finding) for finding in ordered))


def run_lint(options: LintOptions) -> int:
    """Scan and print the results; the exit code of `rulepack lint`."""
    run = build_run(options)
    user_rules = find_user_rules() if options.personal_rules else None
    result = run_lint_scan(run, user_rules=user_rules)
    if result.report:
        write_output(result.report.stdout)
        write_to_stream(sys.stderr, result.report.stderr)
    if options.changed_lines_only and not options.json_output:
        log_step_messages(result.step)
        write_findings(result.step.findings)
    report_results(
        command="lint",
        results={"scan": result.step},
        json_output=options.json_output,
    )
    return 0 if result.step.ok else 1
