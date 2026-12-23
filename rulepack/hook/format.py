from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path

from pydantic import Field

from rulepack.config import StrictModel
from rulepack.engine import Finding
from rulepack.lint import StepResult

from .policy import SEVERITY_RANK, rank_finding_severity

POST_EDIT_CHAR_BUDGET = 600
STOP_CHAR_BUDGET = 1600
MAX_MESSAGE_CHARS = 160
MAX_ERROR_CHARS = 240


class ProjectScan(StrictModel):
    """One project's scan outcome, with its label for multi-project reports."""

    project: str = Field(
        default="",
        description="Project label relative to the workspace; empty for one project.",
    )
    scan: StepResult = Field(description="The scan result for this project.")
    priority_files: set[str] = Field(
        default_factory=set,
        description="Normalized relative file paths observed in post-edit, prioritized first.",
    )


class FindingsReport(StrictModel):
    """The report's lines and the findings it left out to fit its budget."""

    lines: list[str] = Field(
        default_factory=list, description="Report lines; empty for clean scans."
    )
    omitted: dict[str, list[Finding]] = Field(
        default_factory=dict,
        description="Findings left out of the report, keyed by project label.",
    )


class FindingGroup(StrictModel):
    """Findings grouped by project, file, rule and normalized message."""

    project: str = Field(description="Project label the findings belong to.")
    is_fallback: bool = Field(
        default=False,
        description="True for files post-edit never observed, listed after observed files.",
    )
    severity_rank: int = Field(
        description="Lowest policy rank in the group appears first."
    )
    line: str = Field(description="Rendered diagnostic line for this group.")
    locations: int = Field(description="Distinct locations in this group.")
    findings: list[Finding] = Field(description="Findings in this group.")


def collapse_text(text: str) -> str:
    """Replace non-printable characters and runs of whitespace with single spaces."""
    printable = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(printable.split())


def truncate_text(text: str, *, limit: int) -> str:
    """Cap text at `limit` characters, ending with an ellipsis when truncated."""
    if len(text) <= limit:
        return text
    if limit <= 3:
        return "." * limit
    return text[: limit - 3].rstrip() + "..."


def format_project_label(*, root: Path, workspace: Path) -> str:
    """A project root relative to its workspace, using POSIX separators."""
    if root.is_relative_to(workspace):
        return root.relative_to(workspace).as_posix()
    return root.as_posix()


def _group_by_location(findings: list[Finding]) -> list[list[Finding]]:
    """Findings that share a range, in order of their ranges."""
    by_location: dict[tuple[int, int, int, int], list[Finding]] = defaultdict(list)
    for item in findings:
        key = (
            item.line,
            item.column or 0,
            item.end_line or item.line,
            item.end_column or 0,
        )
        by_location[key].append(item)
    return [by_location[key] for key in sorted(by_location)]


def _format_precise_location(finding: Finding) -> str:
    end_line = finding.end_line if finding.end_line is not None else finding.line
    if finding.column is not None and finding.end_column is not None:
        return f"{finding.line}:{finding.column}-{end_line}:{finding.end_column}"
    if finding.column is not None:
        return f"{finding.line}:{finding.column}"
    if end_line != finding.line:
        return f"{finding.line}-{end_line}"
    return str(finding.line)


def _compact_locations(locations: list[list[Finding]]) -> str:
    """Merge consecutive lines only when a line number identifies one range."""
    starts = Counter(items[0].line for items in locations)
    tokens: list[tuple[int, str]] = []
    previous = None
    for items in locations:
        finding = items[0]
        line = finding.line
        simple = starts[line] == 1 and finding.end_line in (None, line)
        if simple and previous == line - 1:
            start_line = tokens[-1][0]
            tokens[-1] = (start_line, f"{start_line}-{line}")
        else:
            text = str(line) if simple else _format_precise_location(finding)
            tokens.append((line, text))
        previous = line if simple else None
    return ", ".join(text for _, text in tokens)


def _collect_engine_errors(failed_scans: list[ProjectScan]) -> tuple[list[str], bool]:
    errors: list[str] = []
    truncated = False
    for entry in sorted(failed_scans, key=lambda item: item.project):
        raw_messages = entry.scan.messages or (
            [] if entry.scan.findings else ["scan failed"]
        )
        normalized = sorted({
            collapse_text(message) or "scan failed" for message in raw_messages
        })
        for message in normalized:
            prefixed = f"[{entry.project}] {message}" if entry.project else message
            capped = truncate_text(prefixed, limit=MAX_ERROR_CHARS)
            truncated |= len(capped) < len(prefixed)
            errors.append(capped)
    return errors, truncated


def _format_group_line(
    *, project: str, file: str, rule: str, message: str, locations: list[list[Finding]]
) -> str:
    path = f"{project}/{file}" if project and project != "." else file
    text = truncate_text(message, limit=MAX_MESSAGE_CHARS)
    if text and text[-1] not in ".!?":
        text += "."
    first = locations[0][0]
    single = len(locations) == 1 and first.end_line in (None, first.line)
    label = "Line" if single else "Lines"
    prefix = f"{path} {rule}: {text} {label}" if text else f"{path} {rule}: {label}"
    return f"{prefix} {_compact_locations(locations)}."


def build_group_key(finding: Finding) -> tuple[str, str]:
    return finding.rule or "<unknown>", collapse_text(finding.message or "")


def _collect_finding_groups(
    failed_scans: list[ProjectScan],
) -> tuple[list[FindingGroup], bool]:
    grouped: dict[tuple[str, str, str, str], list[Finding]] = defaultdict(list)
    prioritized: dict[str, set[str]] = defaultdict(set)
    for entry in failed_scans:
        prioritized[entry.project].update(entry.priority_files)
        for finding in entry.scan.findings:
            key = (
                entry.project,
                finding.file or "<unknown>",
                *build_group_key(finding),
            )
            grouped[key].append(finding)

    groups: list[FindingGroup] = []
    truncated = False
    for (project, file, rule, message), findings in sorted(grouped.items()):
        truncated |= len(message) > MAX_MESSAGE_CHARS
        locations = _group_by_location(findings)
        is_fallback_file = (
            bool(prioritized[project])
            and file.replace("\\", "/") not in prioritized[project]
        )
        groups.append(
            FindingGroup(
                project=project,
                is_fallback=is_fallback_file,
                severity_rank=min(rank_finding_severity(item) for item in findings),
                line=_format_group_line(
                    project=project,
                    file=file,
                    rule=rule,
                    message=message,
                    locations=locations,
                ),
                locations=len(locations),
                findings=[item for items in locations for item in items],
            )
        )
    groups.sort(key=lambda group: (group.is_fallback, group.severity_rank))
    return groups, truncated


def _collect_omitted_findings(groups: list[FindingGroup]) -> dict[str, list[Finding]]:
    omitted: dict[str, list[Finding]] = defaultdict(list)
    for group in groups:
        omitted[group.project].extend(group.findings)
    return dict(omitted)


def _format_omission_footer(
    *,
    errors: int = 0,
    groups: list[FindingGroup] | None = None,
    command: str,
) -> str:
    hidden_groups = groups or []
    findings = sum(group.locations for group in hidden_groups)
    finding_errors = sum(
        group.locations
        for group in hidden_groups
        if group.severity_rank == SEVERITY_RANK["error"]
    )
    parts = []
    if errors:
        parts.append(f"{errors} more {'error' if errors == 1 else 'errors'}")
    if findings:
        detail = f"{findings} more {'finding' if findings == 1 else 'findings'}"
        if finding_errors:
            noun = "error" if finding_errors == 1 else "errors"
            detail += f" ({finding_errors} {noun})"
        parts.append(detail)
    prefix = f"... {', '.join(parts)} omitted." if parts else "... details truncated."
    return f"{prefix} Run `{command}` at each project root."


class FindingsFormatter(StrictModel):
    char_budget: int = Field(description="Maximum characters in the report.")
    retrieval_command: str = Field(description="Command to recover omitted details.")

    def format(self, scans: Iterable[ProjectScan]) -> FindingsReport:
        """Group findings by project, file, rule and message, bounded to `self.char_budget`."""
        failed_scans = [entry for entry in scans if not entry.scan.ok]
        if not failed_scans:
            return FindingsReport()
        error_lines, errors_truncated = _collect_engine_errors(failed_scans)
        groups, messages_truncated = _collect_finding_groups(failed_scans)

        all_lines = [*error_lines, *(group.line for group in groups)]
        if (
            not errors_truncated
            and not messages_truncated
            and len("\n".join(all_lines)) <= self.char_budget
        ):
            return FindingsReport(lines=all_lines)

        return self._format_within_budget(error_lines=error_lines, groups=groups)

    def _format_within_budget(
        self,
        *,
        error_lines: list[str],
        groups: list[FindingGroup],
    ) -> FindingsReport:
        def footer() -> str:
            return _format_omission_footer(
                errors=len(error_lines),
                groups=groups,
                command=self.retrieval_command,
            )

        reserved_footer_length = max(
            len(footer()),
            len(_format_omission_footer(command=self.retrieval_command)),
        )
        remaining = self.char_budget - reserved_footer_length - 1
        lines: list[str] = []

        def append(line: str) -> bool:
            nonlocal remaining
            if len(line) > remaining:
                if not lines and remaining > 0:
                    lines.append(truncate_text(line, limit=remaining))
                return False
            lines.append(line)
            remaining -= len(line) + 1
            return True

        while error_lines and append(error_lines[0]):
            error_lines = error_lines[1:]
        while groups and not error_lines and append(groups[0].line):
            groups = groups[1:]
        return FindingsReport(
            lines=[*lines, truncate_text(footer(), limit=self.char_budget)],
            omitted=_collect_omitted_findings(groups),
        )
