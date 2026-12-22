import contextlib
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Generator, Iterator
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, ValidationError

from rulepack.config import Severity
from rulepack.engine import Finding
from rulepack.utils import locate_cache_root, write_text_atomically

from .format import build_group_key
from .policy import meets_severity

STATE_FILE_PREFIX = "rulepack-hook-state-"
MAX_TRACKED_FILES = 256
SESSION_LOCK_NAME = "rulepack-hook.lock"
MAX_DISPLAY_GROUPS_PER_FILE = 256
MAX_STATE_FILES = 128


class SessionState(BaseModel):
    """Reported finding counts per scanned file for one project and session."""

    files: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        description="Map of normalized relative file path to reported finding-key counts.",
    )
    edited_files: list[str] = Field(
        default_factory=list,
        description="Normalized relative paths observed in post-edit during this session.",
    )

    @classmethod
    def load(cls, path: Path) -> Self:
        """Load persisted session state, returning empty state if missing or invalid."""
        try:
            # Bytes, not text: invalid UTF-8 must fail validation like malformed JSON.
            return cls.model_validate_json(path.read_bytes())
        except (OSError, ValidationError):
            return cls()

    def save(self, path: Path) -> None:
        """Persist session state atomically, or remove the file when empty."""
        if not self.files and not self.edited_files:
            path.unlink(missing_ok=True)
            return
        write_text_atomically(path=path, text=self.model_dump_json())
        prune_session_states(path.parent)

    def with_edited_files(self, files: set[str]) -> Self:
        """Return a copy with `files` appended to observed post-edit files."""
        edited = list(dict.fromkeys([*self.edited_files, *sorted(files)]))[
            -MAX_TRACKED_FILES:
        ]
        return self.model_copy(update={"edited_files": edited})

    def reconcile(
        self,
        *,
        findings: list[Finding],
        root: Path,
        scanned_files: set[str] | None,
        min_severity: Severity | None = None,
    ) -> "ReconciledFindings":
        """Emit undelivered findings and reconcile counts only for scanned files."""
        grouped: dict[str, list[Finding]] = defaultdict(list)
        for finding in sorted(
            findings,
            key=lambda f: (f.rule or "", f.message or "", f.line, f.column or 0),
        ):
            grouped[normalize_file_key(finding.file or "", root=root)].append(finding)

        unscanned_files = {
            path: counts
            for path, counts in self.files.items()
            if scanned_files is not None and path not in scanned_files
        }
        occurrences: dict[str, list[Occurrence]] = {}
        new_findings: list[Finding] = []
        for path, matches in sorted(grouped.items()):
            path_occurrences: list[Occurrence] = []
            for key, finding, reported in match_occurrences(
                path=root / path, findings=matches, previous=self.files.get(path, {})
            ):
                if not reported:
                    if min_severity and not meets_severity(
                        finding, min_severity=min_severity
                    ):
                        continue
                    new_findings.append(finding)
                path_occurrences.append(
                    Occurrence(finding=finding, key=key, reported=reported)
                )
            if path_occurrences:
                occurrences[path] = path_occurrences

        return ReconciledFindings(
            unscanned_files=unscanned_files,
            occurrences=occurrences,
            edited_files=list(self.edited_files),
            new_findings=new_findings,
        )


class Occurrence(BaseModel):
    """A matched finding with its source key and prior delivery status."""

    finding: Finding = Field(description="The matched finding.")
    key: str = Field(description="Source-content key with line number.")
    reported: bool = Field(description="Whether a matching copy was already reported.")


class ReconciledFindings(BaseModel):
    """Matched occurrences and undelivered findings awaiting formatting."""

    unscanned_files: dict[str, dict[str, int]] = Field(
        default_factory=dict,
        description="Reported finding counts for files outside this scan.",
    )
    occurrences: dict[str, list[Occurrence]] = Field(
        default_factory=dict,
        description="Ordered occurrences per scanned file path.",
    )
    edited_files: list[str] = Field(
        default_factory=list,
        description="Normalized relative paths observed in post-edit during this session.",
    )
    new_findings: list[Finding] = Field(
        description="Findings not yet delivered in this session."
    )

    def finalize(self, omitted: list[Finding] | None = None) -> SessionState:
        """Build the next session state without re-reading source files."""
        omitted_counts = Counter(
            FindingLocation.from_finding(item) for item in (omitted or ())
        )
        next_files = dict(self.unscanned_files)
        for path, path_occurrences in self.occurrences.items():
            updated: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
            for occurrence in path_occurrences:
                if not occurrence.reported:
                    location = FindingLocation.from_finding(occurrence.finding)
                    if omitted_counts[location] > 0:
                        omitted_counts[location] -= 1
                        continue
                updated[build_group_key(occurrence.finding)][occurrence.key] += 1
            if updated:
                next_files[path] = {
                    key: count
                    for group in list(updated.values())[-MAX_DISPLAY_GROUPS_PER_FILE:]
                    for key, count in group.items()
                }
        return SessionState(
            files=dict(list(next_files.items())[-MAX_TRACKED_FILES:]),
            edited_files=list(self.edited_files),
        )


class FindingLocation(BaseModel, frozen=True):
    """Location key for matching omitted findings against new occurrences."""

    file: str | None = Field(description="Reported file path.")
    rule: str | None = Field(description="Rule identifier.")
    message: str | None = Field(description="Finding message.")
    line: int = Field(description="Start line.")
    column: int | None = Field(description="Start column.")
    end_line: int | None = Field(description="End line.")
    end_column: int | None = Field(description="End column.")

    @classmethod
    def from_finding(cls, finding: Finding) -> Self:
        return cls.model_validate(finding, from_attributes=True)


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


def compute_finding_key(finding: Finding, lines: list[str]) -> str:
    source = lines[finding.line - 1 : finding.end_line or finding.line]
    if source and finding.column and finding.end_column:
        source[-1] = source[-1][: finding.end_column - 1]
        source[0] = source[0][finding.column - 1 :]
    identity = (finding.rule, finding.message, finding.column, source)
    return hashlib.blake2s(json.dumps(identity).encode(), digest_size=16).hexdigest()


def match_occurrences(
    *, path: Path, findings: list[Finding], previous: dict[str, int]
) -> Iterator[tuple[str, Finding, bool]]:
    """Match unchanged locations first, then allow remaining copies to shift."""
    lines: list[str] = []
    with contextlib.suppress(OSError):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    remaining: Counter[str] = Counter()
    for key, count in previous.items():
        remaining[key.partition(":")[0]] += count
    matches = [
        (f"{compute_finding_key(finding, lines)}:{finding.line}", finding)
        for finding in findings
    ]
    for key, finding in sorted(matches, key=lambda item: item[0] not in previous):
        identity = key.partition(":")[0]
        yield key, finding, remaining[identity] > 0
        remaining[identity] -= 1


def locate_state_directory() -> Path:
    """The user's own folder for the session lock and state files.

    A folder in the shared temp directory would let one account's lock block another's.
    """
    return locate_cache_root() / "hook"


def find_session_state_path(*, root: Path, session: str) -> Path:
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
    with contextlib.closing(
        sqlite3.connect(directory / SESSION_LOCK_NAME, timeout=timeout)
    ) as lock:
        lock.execute("BEGIN IMMEDIATE")
        yield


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
