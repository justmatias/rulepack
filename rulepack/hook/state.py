import contextlib
import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from rulepack.engine import Finding
from rulepack.utils import write_text_atomically

STATE_FILE_PREFIX = "rulepack-hook-state-"
MAX_TRACKED_FILES = 256
MAX_FINDINGS_PER_FILE = 256
MAX_STATE_FILES = 128


class SessionState(BaseModel):
    """Reported finding counts per scanned file for one project and session."""

    files: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        description="Map of normalized relative file path to reported finding-key counts.",
    )


class ReconciledFindings(BaseModel):
    """Updated session state and the findings not yet delivered in this session."""

    state: SessionState = Field(
        description="Updated session state after reconciliation."
    )
    new_findings: list[Finding] = Field(
        description="Findings not yet delivered in this session."
    )


def normalize_file_key(path: str | Path, *, root: Path) -> str:
    """Normalize a file path to POSIX form relative to `root` when possible."""
    candidate = Path(path)
    if candidate.is_absolute():
        resolved = candidate.resolve()
        try:
            return resolved.relative_to(root.resolve()).as_posix()
        except ValueError:
            return resolved.as_posix()
    return candidate.as_posix().replace("\\", "/")


def reconcile_findings(
    *,
    state: SessionState,
    findings: list[Finding],
    root: Path,
    scanned_files: set[str] | None,
    max_delivered: int | None = None,
) -> ReconciledFindings:
    """Emit undelivered findings and reconcile counts only for scanned files."""
    grouped: dict[str, dict[str, list[Finding]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for finding in sorted(
        findings,
        key=lambda f: (f.line, f.column or 0, f.end_line or 0, f.end_column or 0),
    ):
        file_key = normalize_file_key(finding.file or "", root=root)
        finding_key = json.dumps(
            [finding.rule or "", finding.message or ""], separators=(",", ":")
        )
        grouped[file_key][finding_key].append(finding)

    next_files = (
        {
            path: dict(counts)
            for path, counts in state.files.items()
            if path not in scanned_files
        }
        if scanned_files is not None
        else {}
    )
    new_findings: list[Finding] = []
    for file_key in sorted(grouped):
        updated: dict[str, int] = {}
        for finding_key, occurrences in sorted(grouped[file_key].items()):
            reported = state.files.get(file_key, {}).get(finding_key, 0)
            delivered = occurrences[reported:]
            if max_delivered is not None:
                delivered = delivered[: max(0, max_delivered - len(new_findings))]
            new_findings.extend(delivered)
            if reported or delivered:
                updated[finding_key] = min(len(occurrences), reported) + len(delivered)
        if updated:
            next_files[file_key] = dict(list(updated.items())[-MAX_FINDINGS_PER_FILE:])

    return ReconciledFindings(
        state=SessionState(files=dict(list(next_files.items())[-MAX_TRACKED_FILES:])),
        new_findings=new_findings,
    )


def find_session_state_path(*, root: Path, session: str) -> Path:
    """Temp file storing reported findings for one project and session."""
    key = hashlib.sha256(
        json.dumps([str(root.resolve()), session]).encode("utf-8")
    ).hexdigest()
    return Path(tempfile.gettempdir()) / f"{STATE_FILE_PREFIX}{key}.json"


def load_session_state(path: Path) -> SessionState:
    """Load persisted session state, returning empty state if missing or invalid."""
    try:
        return SessionState.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError):
        return SessionState()


def prune_session_states(directory: Path, *, keep: int = MAX_STATE_FILES) -> None:
    """Keep at most `keep` most recently modified session state files."""
    candidates = list(directory.glob(f"{STATE_FILE_PREFIX}*.json"))
    if len(candidates) <= keep:
        return
    ranked = sorted(
        candidates,
        key=lambda candidate: candidate.stat().st_mtime if candidate.exists() else 0.0,
        reverse=True,
    )
    for stale in ranked[keep:]:
        with contextlib.suppress(OSError):
            stale.unlink()


def save_session_state(*, path: Path, state: SessionState) -> None:
    """Persist session state atomically, or remove the file when empty."""
    if not state.files:
        path.unlink(missing_ok=True)
        return
    write_text_atomically(path=path, text=state.model_dump_json())
    prune_session_states(path.parent)
