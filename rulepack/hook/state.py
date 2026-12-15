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


def finding_key(finding: Finding) -> str:
    """Stable identity for one finding across line shifts within a file."""
    return json.dumps(
        [finding.rule or "", finding.message or ""], separators=(",", ":")
    )


def _finding_sort_key(finding: Finding) -> tuple[int, int, int, int]:
    return (
        finding.line,
        finding.column or 0,
        finding.end_line or 0,
        finding.end_column or 0,
    )


def _bound_dict[V](mapping: dict[str, V], *, limit: int) -> dict[str, V]:
    if len(mapping) <= limit:
        return mapping
    items = list(mapping.items())
    return dict(items[-limit:])


def _reconcile_file(
    *,
    previous_counts: dict[str, int],
    current_groups: dict[str, list[Finding]],
    delivered_so_far: int,
    max_delivered: int | None,
) -> tuple[dict[str, int], list[Finding]]:
    updated_counts: dict[str, int] = {}
    new_findings: list[Finding] = []
    for fkey in sorted(current_groups):
        occurrences = sorted(current_groups[fkey], key=_finding_sort_key)
        already_reported = previous_counts.get(fkey, 0)
        excess = occurrences[already_reported:]
        if max_delivered is not None:
            remaining = max(0, max_delivered - delivered_so_far - len(new_findings))
            delivered = excess[:remaining]
        else:
            delivered = excess
        new_findings.extend(delivered)
        total_recorded = min(len(occurrences), already_reported) + len(delivered)
        if total_recorded > 0:
            updated_counts[fkey] = total_recorded
    return _bound_dict(updated_counts, limit=MAX_FINDINGS_PER_FILE), new_findings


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
    for finding in findings:
        file_key = normalize_file_key(finding.file or "", root=root)
        grouped[file_key][finding_key(finding)].append(finding)

    next_files: dict[str, dict[str, int]] = {}
    if scanned_files is not None:
        next_files = {
            file_key: dict(counts)
            for file_key, counts in state.files.items()
            if file_key not in scanned_files
        }
        reconciled_files = scanned_files | set(grouped)
    else:
        reconciled_files = set(grouped)

    new_findings: list[Finding] = []
    for file_key in sorted(reconciled_files):
        updated_counts, file_new = _reconcile_file(
            previous_counts=state.files.get(file_key, {}),
            current_groups=grouped.get(file_key, {}),
            delivered_so_far=len(new_findings),
            max_delivered=max_delivered,
        )
        new_findings.extend(file_new)
        if updated_counts:
            next_files[file_key] = updated_counts

    bounded_files = _bound_dict(next_files, limit=MAX_TRACKED_FILES)
    return ReconciledFindings(
        state=SessionState(files=bounded_files), new_findings=new_findings
    )


def find_session_state_path(*, root: Path, session: str) -> Path:
    """Temp file storing reported findings for one project and session."""
    key = hashlib.sha256(
        json.dumps([str(root.resolve()), session]).encode("utf-8")
    ).hexdigest()
    return Path(tempfile.gettempdir()) / f"{STATE_FILE_PREFIX}{key}.json"


def load_session_state(path: Path) -> SessionState:
    """Load persisted session state, returning empty state if missing or invalid."""
    if not path.is_file():
        return SessionState()
    try:
        return SessionState.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError):
        return SessionState()


def prune_session_states(directory: Path, *, keep: int = MAX_STATE_FILES) -> None:
    """Keep at most `keep` most recently modified session state files."""
    candidates = list(directory.glob(f"{STATE_FILE_PREFIX}*.json"))
    if len(candidates) <= keep:
        return
    stamped: list[tuple[float, Path]] = []
    for candidate in candidates:
        with contextlib.suppress(OSError):
            stamped.append((candidate.stat().st_mtime, candidate))
    stamped.sort(key=lambda item: item[0], reverse=True)
    for _, stale in stamped[keep:]:
        with contextlib.suppress(OSError):
            stale.unlink(missing_ok=True)


def save_session_state(*, path: Path, state: SessionState) -> None:
    """Persist session state atomically, or remove the file when empty."""
    if not state.files:
        path.unlink(missing_ok=True)
        return
    write_text_atomically(path=path, text=state.model_dump_json())
    prune_session_states(path.parent)
