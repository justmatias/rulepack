from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.hook import (
    HARNESS_SETUPS,
    HarnessSetup,
    RawHookFile,
    RawHookFileRead,
    UnreadableRawHookFile,
)
from rulepack.core.ports import HookSettingsReader


@dataclass(slots=True)
class FakeHookSettingsReader(HookSettingsReader):
    files: dict[Path, bytes | Exception] = field(default_factory=dict)

    def discover_raw_hook_files(
        self, *, project: Path, home: Path
    ) -> list[RawHookFileRead]:
        found: list[RawHookFileRead] = []
        for harness in HARNESS_SETUPS:
            candidates = dict.fromkeys([
                *(project / name for name in harness.project_files),
                *(home / name for name in harness.user_files),
            ])
            found.extend(
                self._load(harness, path) for path in candidates if path in self.files
            )
        return found

    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        project_paths = [project / name for name in harness.project_files]
        user_paths = [home / name for name in harness.user_files]
        chosen, other = (
            (user_paths, project_paths) if user_scope else (project_paths, user_paths)
        )
        seen = set(chosen)
        return (
            [self._load(harness, path) for path in chosen],
            [self._load(harness, path) for path in other if path not in seen],
        )

    def _load(self, harness: HarnessSetup, path: Path) -> RawHookFileRead:
        entry = self.files.get(path, b"")
        if isinstance(entry, Exception):
            return UnreadableRawHookFile(harness=harness, path=path, error=entry)
        return RawHookFile(harness=harness, path=path, content=entry)
