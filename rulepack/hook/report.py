import time
from contextlib import nullcontext
from pathlib import Path

from pydantic import Field

from rulepack.config import Severity
from rulepack.lint import StepResult
from rulepack.utils import StrictModel

from .format import FindingsFormatter, ProjectScan, SessionScope
from .policy import filter_scan_result
from .state import (
    ReconciledFindings,
    SessionState,
    find_session_state_path,
    locate_state_directory,
    lock_session_states,
)


class PendingHistory(StrictModel):
    project: str = Field(description="Label of the project the history belongs to.")
    path: Path = Field(description="File storing the session's history.")
    reconciled: ReconciledFindings = Field(
        description="Reconciled occurrences awaiting formatting."
    )


class FindingsReporter(StrictModel):
    """Format one run's scans and record what was delivered per session."""

    min_severity: Severity = Field(description="Minimum severity to report.")
    deadline: float = Field(
        description="Monotonic deadline for acquiring the session lock."
    )
    formatter: FindingsFormatter = Field(description="Renders the report lines.")

    def report(self, scans: list[ProjectScan]) -> list[str]:
        """The report's lines; history is saved for delivered findings only."""
        tracked = any(item.scope for item in scans)
        lock = (
            lock_session_states(
                locate_state_directory(),
                timeout=max(0.0, self.deadline - time.monotonic()),
            )
            if tracked
            else nullcontext()
        )
        with lock:
            visible: list[ProjectScan] = []
            histories: list[PendingHistory] = []
            for item in scans:
                if item.scope is None:
                    scan = filter_scan_result(item.scan, min_severity=self.min_severity)
                else:
                    history = self._reconcile_history(item, scope=item.scope)
                    histories.append(history)
                    findings = history.reconciled.new_findings
                    scan = StepResult(ok=not findings, findings=findings)
                visible.append(ProjectScan(project=item.project, scan=scan))
            report = self.formatter.format(visible)
            for history in histories:
                omitted = report.omitted.get(history.project, [])
                history.reconciled.finalize(omitted).save(history.path)
            return report.lines

    def _reconcile_history(
        self, item: ProjectScan, *, scope: SessionScope
    ) -> PendingHistory:
        path = find_session_state_path(root=scope.root, session=scope.session)
        reconciled = SessionState.load(path).reconcile(
            findings=item.scan.findings,
            root=scope.root,
            scanned_files=scope.scanned_files,
            min_severity=self.min_severity,
        )
        return PendingHistory(project=item.project, path=path, reconciled=reconciled)
