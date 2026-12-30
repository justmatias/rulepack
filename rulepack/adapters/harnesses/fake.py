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
            paths = harness.list_hook_paths(
                project=project, home=home, resolve=Path.resolve
            )
            found.extend(
                self._to_read(harness=harness, path=path, entry=entry)
                for path in paths
                if (entry := entries.get(path.resolve())) is not None
                and not isinstance(entry, IsADirectoryError)
            )
        return found

    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        entries = self._resolved_entries()
        paths, others = harness.split_scope_paths(
            user_scope=user_scope, project=project, home=home, resolve=Path.resolve
        )
        return (
            [
                self._to_read(
                    harness=harness,
                    path=path,
                    entry=entries.get(path.resolve(), b""),
                )
                for path in paths
            ],
            [
                self._to_read(
                    harness=harness,
                    path=path,
                    entry=entries.get(path.resolve(), b""),
                )
                for path in others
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
