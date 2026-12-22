import time
from contextlib import nullcontext
from pathlib import Path

from pydantic import Field

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.lint import StepResult

from .format import FindingsFormatter, ProjectScan
from .state import (
    ReconciledFindings,
    SessionState,
    find_session_state_path,
    lock_session_states,
)


class HookScan(StepResult):
    files: set[str] = Field(description="Project-relative files selected by lint.")


class HookSession(ProjectScan):
    scan: HookScan = Field(description="Scan with the files covered by lint.")
    session: str = Field(description="Harness session identity.")

    root: Path = Field(description="Project root.")
    threshold: Severity = Field(description="Minimum severity to report.")
    deadline: float = Field(
        description="Monotonic deadline for acquiring the session lock."
    )
    record_edited: bool = Field(
        default=False,
        description="Record scanned files as observed post-edit files for this session.",
    )

    @property
    def path(self) -> Path:
        return find_session_state_path(root=self.root, session=self.session)

    def reconcile(
        self, state: SessionState, findings: list[Finding]
    ) -> ReconciledFindings:
        base = state.with_edited_files(self.scan.files) if self.record_edited else state
        return base.reconcile(
            findings=findings,
            root=self.root,
            scanned_files=self.scan.files,
            min_severity=self.threshold,
        )

    def prepare(self) -> "PreparedDelivery":
        state = SessionState.load(self.path)
        result = self.reconcile(state, self.scan.findings)
        return PreparedDelivery(
            project=self.project,
            scan=StepResult(ok=not result.new_findings, findings=result.new_findings),
            priority_files=set(result.edited_files),
            session=self,
            reconciled=result,
        )

    @classmethod
    def report(
        cls, pending: list[ProjectScan], formatter: FindingsFormatter
    ) -> list[str]:
        tracked = [item for item in pending if isinstance(item, cls)]
        lock = (
            lock_session_states(
                tracked[0].path.parent,
                timeout=max(
                    0.0, min(item.deadline for item in tracked) - time.monotonic()
                ),
            )
            if tracked
            else nullcontext()
        )
        with lock:
            prepared = {item.project: item.prepare() for item in tracked}
            report = formatter.format([
                prepared.get(item.project, item) for item in pending
            ])
            for item in prepared.values():
                item.record(report.omitted.get(item.project, []))
            return report.lines


class PreparedDelivery(ProjectScan):
    session: HookSession = Field(description="Session holding the complete scan.")
    reconciled: ReconciledFindings = Field(
        description="Reconciled occurrences awaiting formatting."
    )

    def record(self, omitted: list[Finding]) -> None:
        self.reconciled.finalize(omitted).save(self.session.path)
