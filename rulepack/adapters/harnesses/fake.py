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
        entries = self._resolved_entries()
        found: list[RawHookFileRead] = []
        for harness in HARNESS_SETUPS:
            unique: dict[Path, Path] = {}
            for path in (
                *(project / name for name in harness.project_files),
                *(home / name for name in harness.user_files),
            ):
                unique.setdefault(path.resolve(), path)
            found.extend(
                self._to_read(harness=harness, path=path, entry=entries[resolved])
                for resolved, path in unique.items()
                if resolved in entries
                and not isinstance(entries[resolved], IsADirectoryError)
            )
        return found

    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        entries = self._resolved_entries()
        project_paths = [project / name for name in harness.project_files]
        user_paths = [home / name for name in harness.user_files]
        chosen, other = (
            (user_paths, project_paths) if user_scope else (project_paths, user_paths)
        )
        seen = {path.resolve() for path in chosen}
        return (
            [
                self._to_read(
                    harness=harness,
                    path=path,
                    entry=entries.get(path.resolve(), b""),
                )
                for path in chosen
            ],
            [
                self._to_read(
                    harness=harness,
                    path=path,
                    entry=entries.get(path.resolve(), b""),
                )
                for path in other
                if path.resolve() not in seen
            ],
        )

    def _resolved_entries(self) -> dict[Path, bytes | Exception]:
        return {path.resolve(): entry for path, entry in self.files.items()}

    @staticmethod
    def _to_read(
        *, harness: HarnessSetup, path: Path, entry: bytes | Exception
    ) -> RawHookFileRead:
        if isinstance(entry, Exception):
            return UnreadableRawHookFile(harness=harness, path=path, error=entry)
        return RawHookFile(harness=harness, path=path, content=entry)
