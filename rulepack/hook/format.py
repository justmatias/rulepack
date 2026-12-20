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


class LocationToken(StrictModel):
    """One rendered location, such as `5`, `1-10` or `2:7-2:15`."""

    text: str = Field(description="The rendered location.")
    locations: int = Field(description="Distinct locations the token covers.")
    findings: list[Finding] = Field(description="Findings at those locations.")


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
    prefix: str = Field(description="Path, rule, message and location label.")
    tokens: list[LocationToken] = Field(description="Sorted location tokens.")

    @staticmethod
    def compact_locations(locations: list[list[Finding]]) -> list[LocationToken]:
        """Merge consecutive lines only when a line number identifies one range."""
        starts = Counter(items[0].line for items in locations)
        tokens: list[LocationToken] = []
        previous = None
        for items in locations:
            finding = items[0]
            line = finding.line
            simple = starts[line] == 1 and finding.end_line in (None, line)
            if simple and previous == line - 1:
                run = tokens[-1]
                run.text = f"{run.findings[0].line}-{line}"
                run.locations += 1
                run.findings.extend(items)
            else:
                text = str(line) if simple else _format_precise_location(finding)
                tokens.append(LocationToken(text=text, locations=1, findings=items))
            previous = line if simple else None
        return tokens

    @property
    def total_locations(self) -> int:
        return sum(token.locations for token in self.tokens)

    def render(self, limit: int | None = None) -> str:
        shown = self.tokens[:limit]
        hidden = self.total_locations - sum(token.locations for token in shown)
        locations = ", ".join(token.text for token in shown)
        suffix = f" (+{hidden} more)" if hidden else ""
        return f"{self.prefix} {locations}{suffix}."

    def fit(self, remaining: int) -> int:
        """How many location tokens fit in `remaining` characters, at least one."""
        length = len(self.prefix)
        limit = 0
        for token in self.tokens:
            length += len(token.text) + 2
            if length > remaining:
                break
            limit += 1
        while limit > 1 and len(self.render(limit)) > remaining:
            limit -= 1
        return max(limit, 1)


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


def _format_prefix(
    *, project: str, file: str, rule: str, message: str, locations: list[list[Finding]]
) -> str:
    path = f"{project}/{file}" if project and project != "." else file
    text = truncate_text(message, limit=MAX_MESSAGE_CHARS)
    if text and text[-1] not in ".!?":
        text += "."
    first = locations[0][0]
    single = len(locations) == 1 and first.end_line in (None, first.line)
    label = "Line" if single else "Lines"
    return f"{path} {rule}: {text} {label}" if text else f"{path} {rule}: {label}"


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
                prefix=_format_prefix(
                    project=project,
                    file=file,
                    rule=rule,
                    message=message,
                    locations=locations,
                ),
                tokens=FindingGroup.compact_locations(locations),
            )
        )
    groups.sort(key=lambda group: (group.is_fallback, group.severity_rank))
    return groups, truncated


def _collect_rule_notes(failed_scans: list[ProjectScan]) -> list[str]:
    notes: dict[str, tuple[int, str]] = {}
    all_findings = (
        finding for entry in failed_scans for finding in entry.scan.findings
    )
    for finding in all_findings:
        if finding.rule and finding.note:
            candidate = (rank_finding_severity(finding), finding.note)
            notes[finding.rule] = min(notes.get(finding.rule, candidate), candidate)
    ordered = sorted(notes, key=lambda rule: (notes[rule][0], rule))
    return [f"{rule} note: {notes[rule][1]}" for rule in ordered]


def _collect_omitted_findings(groups: list[FindingGroup]) -> dict[str, list[Finding]]:
    omitted: dict[str, list[Finding]] = defaultdict(list)
    for group in groups:
        for token in group.tokens:
            omitted[group.project].extend(token.findings)
    return dict(omitted)


def _format_omission_footer(
    *,
    errors: int = 0,
    groups: list[FindingGroup] | None = None,
    notes: int = 0,
    command: str,
) -> str:
    hidden_groups = groups or []
    findings = sum(group.total_locations for group in hidden_groups)
    finding_errors = sum(
        group.total_locations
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
    if notes:
        parts.append(f"{notes} {'note' if notes == 1 else 'notes'}")
    prefix = f"... {', '.join(parts)} omitted." if parts else "... details truncated."
    return f"{prefix} Run `{command}` at each project root."


class FindingsFormatter(StrictModel):
    include_notes: bool = Field(description="Include rule notes when space permits.")
    char_budget: int = Field(description="Maximum characters in the report.")
    retrieval_command: str = Field(description="Command to recover omitted details.")

    def format(self, scans: Iterable[ProjectScan]) -> FindingsReport:
        """Group findings by project, file, rule and message, bounded to `self.char_budget`."""
        failed_scans = [entry for entry in scans if not entry.scan.ok]
        if not failed_scans:
            return FindingsReport()
        error_lines, errors_truncated = _collect_engine_errors(failed_scans)
        groups, messages_truncated = _collect_finding_groups(failed_scans)
        note_lines = _collect_rule_notes(failed_scans) if self.include_notes else []

        all_lines = [*error_lines, *(group.render() for group in groups), *note_lines]
        if (
            not errors_truncated
            and not messages_truncated
            and len("\n".join(all_lines)) <= self.char_budget
        ):
            return FindingsReport(lines=all_lines)

        return self._format_within_budget(
            error_lines=error_lines,
            groups=groups,
            note_lines=note_lines,
        )

    def _format_within_budget(
        self,
        *,
        error_lines: list[str],
        groups: list[FindingGroup],
        note_lines: list[str],
    ) -> FindingsReport:
        def footer() -> str:
            return _format_omission_footer(
                errors=len(error_lines),
                groups=groups,
                notes=len(note_lines),
                command=self.retrieval_command,
            )

        # Reserve the longest summary before choosing which locations to report.
        summary = footer()
        remaining = (
            self.char_budget
            - max(
                len(summary),
                len(_format_omission_footer(command=self.retrieval_command)),
            )
            - 1
        )
        lines: list[str] = []

        def append(line: str, *, fallback: str | None = None) -> bool:
            nonlocal remaining
            if len(line) > remaining:
                if not lines and remaining > 0:
                    lines.append(truncate_text(fallback or line, limit=remaining))
                return False
            lines.append(line)
            remaining -= len(line) + 1
            return True

        while error_lines and append(error_lines[0]):
            error_lines = error_lines[1:]
        while groups and not error_lines:
            group = groups[0]
            limit = group.fit(remaining)
            if not append(group.render(limit), fallback=group.prefix):
                break
            if limit < len(group.tokens):
                rest = group.model_copy(update={"tokens": group.tokens[limit:]})
                groups = [rest, *groups[1:]]
                break
            groups = groups[1:]
        while note_lines and not (error_lines or groups) and append(note_lines[0]):
            note_lines = note_lines[1:]
        return FindingsReport(
            lines=[*lines, truncate_text(footer(), limit=self.char_budget)],
            omitted=_collect_omitted_findings(groups),
        )
