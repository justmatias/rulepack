from collections import defaultdict
from collections.abc import Iterable
from typing import assert_never

from pydantic import Field

from rulepack.core.models.hook import FindingsReport, ProjectScan
from rulepack.core.models.lint import (
    Finding,
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    StepPassed,
    StepResult,
    StepSkipped,
    list_findings,
)
from rulepack.core.shared import StrictModel, collapse_text, truncate_text

from .policy import rank_finding_severity

POST_EDIT_CHAR_BUDGET = 600
STOP_CHAR_BUDGET = 1600
MAX_MESSAGE_CHARS = 160
MAX_ERROR_CHARS = 240


class ReportEntry(StrictModel):
    """One report line; on its own, an engine error."""

    text: str = Field(description="Rendered line.")
    truncated: bool = Field(description="Whether the line lost text to its cap.")


class FindingEntry(ReportEntry):
    """The report line of one finding."""

    project: str = Field(description="Project label of the finding.")
    finding: Finding = Field(description="The finding the line renders.")


def build_group_key(finding: Finding) -> tuple[str, str]:
    return finding.rule, collapse_text(finding.message)


def list_error_messages(scan: StepResult) -> list[str]:
    """What a failed scan says besides its findings."""
    match scan:
        case StepFailedError(messages=messages):
            return messages
        case StepFailedReport():
            return ["scan failed"]
        case StepPassed() | StepSkipped() | StepFailedFindings():
            return []
        case _ as unreachable:
            assert_never(unreachable)


def collect_error_entries(scans: list[ProjectScan]) -> list[ReportEntry]:
    entries: list[ReportEntry] = []
    for entry in sorted(scans, key=lambda item: item.project):
        raw_messages = list_error_messages(entry.scan)
        normalized = sorted({
            collapse_text(message) or "scan failed" for message in raw_messages
        })
        for message in normalized:
            prefixed = (
                f"[{entry.project}] {message}"
                if entry.project and entry.project != "."
                else message
            )
            capped = truncate_text(prefixed, limit=MAX_ERROR_CHARS)
            entries.append(
                ReportEntry(text=capped, truncated=len(capped) < len(prefixed))
            )
    return entries


def format_finding_entry(
    *, project: str, finding: Finding, explain: bool
) -> FindingEntry:
    path = f"{project}/{finding.file}" if project and project != "." else finding.file
    rule, message = build_group_key(finding)
    if not explain:
        message = ""
    capped = truncate_text(message, limit=MAX_MESSAGE_CHARS)
    prefix = f"{path}:{finding.line} {rule}"
    return FindingEntry(
        text=f"{prefix}: {capped}" if capped else prefix,
        truncated=len(capped) < len(message),
        project=project,
        finding=finding,
    )


def rank_finding(pair: tuple[str, Finding]) -> tuple[int, str, str, int, int, str]:
    project, finding = pair
    return (
        rank_finding_severity(finding),
        project,
        finding.file,
        finding.line,
        finding.column,
        finding.rule,
    )


def collect_finding_entries(scans: list[ProjectScan]) -> list[FindingEntry]:
    """One entry per finding, by severity, then path and line.

    Only the first finding of each rule and message carries the message.
    """
    findings = [
        (entry.project, finding)
        for entry in scans
        for finding in list_findings(entry.scan)
    ]
    explained: set[tuple[str, str]] = set()
    entries: list[FindingEntry] = []
    for project, finding in sorted(findings, key=rank_finding):
        group = build_group_key(finding)
        entries.append(
            format_finding_entry(
                project=project, finding=finding, explain=group not in explained
            )
        )
        explained.add(group)
    return entries


class FindingsFormatter(StrictModel):
    char_budget: int = Field(description="Maximum characters in the report.")
    retrieval_command: str = Field(description="Command to recover omitted details.")

    def format(self, scans: Iterable[ProjectScan]) -> FindingsReport:
        """One line per engine error and finding, bounded to `self.char_budget`."""
        scans = list(scans)
        entries = [*collect_error_entries(scans), *collect_finding_entries(scans)]
        lines = [entry.text for entry in entries]
        truncated = any(entry.truncated for entry in entries)
        if not truncated and len("\n".join(lines)) <= self.char_budget:
            return FindingsReport(lines=lines)

        shown = 0
        length = 0
        for line in lines:
            length += len(line) + 1
            footer = self._format_footer(len(lines) - shown - 1)
            if length + len(footer) > self.char_budget:
                break
            shown += 1

        omitted: dict[str, list[Finding]] = defaultdict(list)
        for entry in entries[shown:]:
            if isinstance(entry, FindingEntry):
                omitted[entry.project].append(entry.finding)
        return FindingsReport(
            lines=[*lines[:shown], self._format_footer(len(entries) - shown)],
            omitted=dict(omitted),
        )

    def _format_footer(self, omitted: int) -> str:
        detail = f"{omitted} more omitted" if omitted else "details truncated"
        return f"... {detail}. Run `{self.retrieval_command}` at each project root."
