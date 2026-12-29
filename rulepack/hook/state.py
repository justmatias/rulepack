import contextlib
import hashlib
import json
import sqlite3
import time
from collections import Counter, defaultdict
from collections.abc import Generator, Iterator
from pathlib import Path

from pydantic import Field, ValidationError

from rulepack.adapters.runtime import (
    locate_cache_root,
    prune_oldest_files,
    write_text_atomically,
)
from rulepack.core.errors import OperationalError
from rulepack.core.models.hook import (
    ProjectScan,
    ReportedCounts,
    SessionState,
    TrackedScan,
)
from rulepack.core.models.lint import Finding, judge_findings, list_findings
from rulepack.core.ports import ProjectStore
from rulepack.core.shared import Severity, StrictModel, normalize_file_key

from .format import FindingsFormatter, build_group_key
from .policy import filter_scan_result, meets_severity

STATE_FILE_PREFIX = "rulepack-hook-state-"
MAX_TRACKED_FILES = 256
SESSION_LOCK_NAME = "rulepack-hook.lock"
MAX_DISPLAY_GROUPS_PER_FILE = 256
MAX_STATE_FILES = 128


class SessionLockError(OperationalError):
    """The session lock file cannot be opened or locked."""


def load_session_state(path: Path) -> SessionState:
    """Load persisted session state, returning empty state if missing or invalid."""
    try:
        # Bytes, not text: invalid UTF-8 must fail validation like malformed JSON.
        return SessionState.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return SessionState()


def save_session_state(*, state: SessionState, path: Path) -> None:
    """Persist session state atomically, or remove the file when empty."""
    if not state.files:
        path.unlink(missing_ok=True)
        return
    write_text_atomically(path=path, text=state.model_dump_json())
    prune_oldest_files(
        directory=path.parent,
        pattern=f"{STATE_FILE_PREFIX}*.json",
        keep=MAX_STATE_FILES,
    )


# pylint: disable-next=too-many-arguments  # the ports are bundled in a later PR
def reconcile_session_state(
    *,
    state: SessionState,
    findings: list[Finding],
    root: Path,
    scanned_files: set[str],
    min_severity: Severity,
    projects: ProjectStore,
) -> "ReconciledFindings":
    """Match findings against the session's history, keeping unscanned files."""
    grouped: dict[str, list[Finding]] = defaultdict(list)
    for finding in sorted(
        findings,
        key=lambda f: (f.rule, f.message, f.line, f.column),
    ):
        grouped[normalize_file_key(finding.file, root=root)].append(finding)

    unscanned_files = {
        path: counts
        for path, counts in state.files.items()
        if path not in scanned_files
    }
    occurrences: dict[str, list[Occurrence]] = defaultdict(list)
    for path, matches in sorted(grouped.items()):
        for occurrence in match_occurrences(
            lines=projects.read_source_lines(root / path),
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
    """A matched finding with its source key and prior delivery status."""

    finding: Finding = Field(description="The matched finding.")
    key: str = Field(description="Source-content key with line number.")
    reported: bool = Field(description="Whether a matching copy was already reported.")


class ReconciledFindings(StrictModel):
    """Matched occurrences and undelivered findings awaiting formatting."""

    unscanned_files: ReportedCounts = Field(
        description="Reported finding counts for files outside this scan.",
    )
    occurrences: dict[str, list[Occurrence]] = Field(
        description="Ordered occurrences per scanned file path.",
    )

    @property
    def new_findings(self) -> list[Finding]:
        """Findings not yet delivered in this session."""
        return [
            occurrence.finding
            for path_occurrences in self.occurrences.values()
            for occurrence in path_occurrences
            if not occurrence.reported
        ]

    def finalize(self, omitted: list[Finding]) -> SessionState:
        """Build the next session state, leaving out new findings in `omitted`."""
        unseen = Counter(item.model_dump_json() for item in omitted)
        next_files = dict(self.unscanned_files)
        for path, path_occurrences in self.occurrences.items():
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
    *, lines: list[str], findings: list[Finding], previous: dict[str, int]
) -> Iterator[Occurrence]:
    """Match unchanged locations first, then allow remaining copies to shift."""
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


def locate_state_directory() -> Path:
    """The user's own folder for the session lock and state files.

    A folder in the shared temp directory would let one account's lock block another's.
    """
    return locate_cache_root() / "hook"


def locate_session_state_path(*, root: Path, session: str) -> Path:
    """File storing reported findings for one project and session."""
    key = hashlib.sha256(
        json.dumps([str(root.resolve()), session]).encode("utf-8")
    ).hexdigest()
    return locate_state_directory() / f"{STATE_FILE_PREFIX}{key}.json"


@contextlib.contextmanager
def lock_session_states(
    directory: Path, *, timeout: float
) -> Generator[None, None, None]:
    """Use SQLite's cross-process writer lock for updates and pruning."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with contextlib.closing(
            sqlite3.connect(directory / SESSION_LOCK_NAME, timeout=timeout)
        ) as lock:
            lock.execute("BEGIN IMMEDIATE")
            yield
    except sqlite3.Error as error:
        raise SessionLockError(str(error)) from error


class FindingsReporter(StrictModel):
    """Format one run's scans and record what was delivered per session."""

    min_severity: Severity = Field(description="Minimum severity to report.")
    deadline: float = Field(
        description="Monotonic deadline for acquiring the session lock."
    )
    formatter: FindingsFormatter = Field(description="Renders the report lines.")

    def report(self, scans: list[ProjectScan], *, projects: ProjectStore) -> list[str]:
        """The report's lines; history is saved for delivered findings only."""
        tracked = any(isinstance(item, TrackedScan) for item in scans)
        lock = (
            lock_session_states(
                locate_state_directory(),
                timeout=max(0.0, self.deadline - time.monotonic()),
            )
            if tracked
            else contextlib.nullcontext()
        )
        with lock:
            visible: list[ProjectScan] = []
            histories: list[tuple[str, Path, ReconciledFindings]] = []
            for item in scans:
                if not isinstance(item, TrackedScan):
                    scan = filter_scan_result(item.scan, min_severity=self.min_severity)
                else:
                    path = locate_session_state_path(
                        root=item.scope.root, session=item.scope.session
                    )
                    reconciled = reconcile_session_state(
                        state=load_session_state(path),
                        findings=list_findings(item.scan),
                        root=item.scope.root,
                        scanned_files=item.scope.scanned_files,
                        min_severity=self.min_severity,
                        projects=projects,
                    )
                    histories.append((item.project, path, reconciled))
                    scan = judge_findings(reconciled.new_findings)
                visible.append(ProjectScan(project=item.project, scan=scan))
            report = self.formatter.format(visible)
            for project, path, reconciled in histories:
                omitted = report.omitted.get(project, [])
                save_session_state(state=reconciled.finalize(omitted), path=path)
            return report.lines
