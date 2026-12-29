from dataclasses import dataclass, field
from pathlib import Path

from rulepack.core.models.hook import HarnessSetup, RawHookFileRead
from rulepack.core.ports import HookSettingsReader


@dataclass(frozen=True, slots=True)
class FakeHookSettingsReader(HookSettingsReader):
    """Hook files given as they would be read, wherever they are asked for."""

    files: list[RawHookFileRead] = field(default_factory=list)

    def discover_raw_hook_files(
        self, *, project: Path, home: Path
    ) -> list[RawHookFileRead]:
        return self.files

    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        return self.files, []
