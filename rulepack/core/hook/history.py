import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field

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
    tracked = [
        finding
        for path, matches in sorted(grouped.items())
        for finding in track_findings(
            path=path,
            lines=read_lines(scope.root / path),
            findings=matches,
            previous=state.files.get(path, {}),
        )
        if finding.reported or meets_severity(finding, min_severity=min_severity)
    ]
    return ReconciledFindings(unscanned_files=unscanned_files, findings=tracked)


class TrackedFinding(Finding):
    path: str = Field(description="Its file, as the history names it.")
    key: str = Field(description="What the history counts it under.")
    reported: bool = Field(description="Whether an earlier report showed it.")


class ReconciledFindings(StrictModel):
    unscanned_files: ReportedCounts
    findings: list[TrackedFinding]

    @property
    def new_findings(self) -> list[Finding]:
        return [finding for finding in self.findings if not finding.reported]


def finalize_session_state(
    reconciled: ReconciledFindings, *, shown: list[TrackedFinding]
) -> SessionState:
    grouped: dict[str, dict[tuple[str, str], Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    reported = [finding for finding in reconciled.findings if finding.reported]
    for finding in (*reported, *shown):
        grouped[finding.path][build_group_key(finding)][finding.key] += 1
    next_files = dict(reconciled.unscanned_files)
    for path, groups in sorted(grouped.items()):
        next_files[path] = {
            key: count
            for group in list(groups.values())[-MAX_DISPLAY_GROUPS_PER_FILE:]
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


def track_findings(
    *, path: str, lines: list[str], findings: list[Finding], previous: dict[str, int]
) -> Iterator[TrackedFinding]:
    remaining: Counter[str] = Counter()
    for key, count in previous.items():
        remaining[key.partition(":")[0]] += count
    matches = [
        (f"{compute_finding_key(finding, lines)}:{finding.line}", finding)
        for finding in findings
    ]
    for key, finding in sorted(matches, key=lambda item: item[0] not in previous):
        identity = key.partition(":")[0]
        yield TrackedFinding(
            **finding.model_dump(), path=path, key=key, reported=remaining[identity] > 0
        )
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
                histories=histories, shown=report.shown, states=states
            )
            return HookRunOutcome(warnings=warnings, lines=report.lines)

    @staticmethod
    def _save_histories(
        *,
        histories: list[tuple[str, SessionScope, ReconciledFindings]],
        shown: dict[str, list[Finding]],
        states: SessionStateTransaction,
    ) -> list[str]:
        """Save each project's history and return a warning for each that fails.

        One failure must not drop the report: the histories already saved would
        suppress findings nobody has seen.
        """
        warnings: list[str] = []
        for project, scope, reconciled in histories:
            state = finalize_session_state(
                reconciled,
                shown=[
                    finding
                    for finding in shown.get(project, [])
                    if isinstance(finding, TrackedFinding)
                ],
            )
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
