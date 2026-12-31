import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from rulepack.core.models.hook import (
    HookRunOutcome,
    ProjectScan,
    ReportedCounts,
    SessionScope,
    SessionState,
    TrackedScan,
)
from rulepack.core.models.lint import Finding, judge_findings, list_findings
from rulepack.core.ports import (
    ProjectStore,
    SessionStateStore,
    SessionStateTransaction,
)
from rulepack.core.shared import (
    MonotonicClock,
    Severity,
    StrictModel,
    normalize_file_key,
)

from .format import FindingsFormatter, build_group_key
from .policy import filter_scan_result, meets_severity

MAX_TRACKED_FILES = 256
MAX_DISPLAY_GROUPS_PER_FILE = 256


def reconcile_session_state(
    *,
    state: SessionState,
    findings: list[Finding],
    scope: SessionScope,
    min_severity: Severity,
    read_lines: Callable[[Path], list[str]],
) -> "ReconciledFindings":
    grouped: dict[str, list[Finding]] = defaultdict(list)
    for finding in sorted(
        findings,
        key=lambda f: (f.rule, f.message, f.line, f.column),
    ):
        grouped[normalize_file_key(finding.file, root=scope.root)].append(finding)

    unscanned_files = {
        path: counts
        for path, counts in state.files.items()
        if path not in scope.scanned_files
    }
    occurrences: dict[str, list[Occurrence]] = defaultdict(list)
    for path, matches in sorted(grouped.items()):
        for occurrence in match_occurrences(
            path=scope.root / path,
            read_lines=read_lines,
            findings=matches,
            previous=state.files.get(path, {}),
        ):
            if occurrence.reported or meets_severity(
                occurrence.finding, min_severity=min_severity
            ):
                occurrences[path].append(occurrence)

    return ReconciledFindings(
        unscanned_files=unscanned_files,
        occurrences=occurrences,
    )


class Occurrence(StrictModel):
    finding: Finding
    key: str
    reported: bool


class ReconciledFindings(StrictModel):
    unscanned_files: ReportedCounts
    occurrences: dict[str, list[Occurrence]]

    @property
    def new_findings(self) -> list[Finding]:
        return [
            occurrence.finding
            for path_occurrences in self.occurrences.values()
            for occurrence in path_occurrences
            if not occurrence.reported
        ]


def finalize_session_state(
    reconciled: ReconciledFindings, *, omitted: list[Finding]
) -> SessionState:
    unseen = Counter(item.model_dump_json() for item in omitted)
    next_files = dict(reconciled.unscanned_files)
    for path, path_occurrences in reconciled.occurrences.items():
        updated: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        for occurrence in path_occurrences:
            if not occurrence.reported:
                identity = occurrence.finding.model_dump_json()
                if unseen[identity]:
                    unseen[identity] -= 1
                    continue
            group = build_group_key(occurrence.finding)
            updated[group][occurrence.key] += 1
        if updated:
            next_files[path] = {
                key: count
                for group in list(updated.values())[-MAX_DISPLAY_GROUPS_PER_FILE:]
                for key, count in group.items()
            }
    return SessionState(files=dict(list(next_files.items())[-MAX_TRACKED_FILES:]))


def compute_finding_key(finding: Finding, lines: list[str]) -> str:
    source = lines[finding.line - 1 : finding.end_line]
    if source:
        source[-1] = source[-1][: finding.end_column - 1]
        source[0] = source[0][finding.column - 1 :]
    identity = (finding.rule, finding.message, finding.column, source)
    return hashlib.blake2s(json.dumps(identity).encode(), digest_size=16).hexdigest()


def match_occurrences(
    *,
    path: Path,
    read_lines: Callable[[Path], list[str]],
    findings: list[Finding],
    previous: dict[str, int],
) -> Iterator[Occurrence]:
    lines = read_lines(path)
    remaining: Counter[str] = Counter()
    for key, count in previous.items():
        remaining[key.partition(":")[0]] += count
    matches = [
        (f"{compute_finding_key(finding, lines)}:{finding.line}", finding)
        for finding in findings
    ]
    for key, finding in sorted(matches, key=lambda item: item[0] not in previous):
        identity = key.partition(":")[0]
        yield Occurrence(finding=finding, key=key, reported=remaining[identity] > 0)
        remaining[identity] -= 1


@dataclass(frozen=True, slots=True, kw_only=True)
class FindingsReporter:
    """`deadline` is the `clock` reading by which the session lock must be taken."""

    state_store: SessionStateStore
    clock: MonotonicClock
    min_severity: Severity
    deadline: float
    formatter: FindingsFormatter

    def report(
        self, scans: list[ProjectScan], *, projects: ProjectStore
    ) -> HookRunOutcome:
        if not any(isinstance(item, TrackedScan) for item in scans):
            report = self.formatter.format([self._filter(item) for item in scans])
            return HookRunOutcome(lines=report.lines)
        timeout = max(0.0, self.deadline - self.clock())
        with self.state_store.transaction(timeout=timeout) as states:
            visible: list[ProjectScan] = []
            histories: list[tuple[str, SessionScope, ReconciledFindings]] = []
            for item in scans:
                if not isinstance(item, TrackedScan):
                    visible.append(self._filter(item))
                    continue
                reconciled = reconcile_session_state(
                    state=states.load(root=item.scope.root, session=item.scope.session),
                    findings=list_findings(item.scan),
                    scope=item.scope,
                    min_severity=self.min_severity,
                    read_lines=projects.read_source_lines,
                )
                histories.append((item.project, item.scope, reconciled))
                scan = judge_findings(reconciled.new_findings)
                visible.append(ProjectScan(project=item.project, scan=scan))
            report = self.formatter.format(visible)
            warnings = self._save_histories(
                histories=histories, omitted=report.omitted, states=states
            )
            return HookRunOutcome(warnings=warnings, lines=report.lines)

    @staticmethod
    def _save_histories(
        *,
        histories: list[tuple[str, SessionScope, ReconciledFindings]],
        omitted: dict[str, list[Finding]],
        states: SessionStateTransaction,
    ) -> list[str]:
        """Save each project's history and return a warning for each that fails.

        One failure must not drop the report: the histories already saved would
        suppress findings nobody has seen.
        """
        warnings: list[str] = []
        for project, scope, reconciled in histories:
            state = finalize_session_state(reconciled, omitted=omitted.get(project, []))
            try:
                states.save(root=scope.root, session=scope.session, state=state)
            except OSError as error:
                warnings.append(
                    f"rulepack hook: history not saved for {scope.root}: {error}"
                )
        return warnings

    def _filter(self, item: ProjectScan) -> ProjectScan:
        scan = filter_scan_result(item.scan, min_severity=self.min_severity)
        return ProjectScan(project=item.project, scan=scan)
