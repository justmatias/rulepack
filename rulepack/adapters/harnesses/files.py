import contextlib
from pathlib import Path

from rulepack.core.models.hook import (
    HARNESS_SETUPS,
    HarnessSetup,
    RawHookFile,
    RawHookFileRead,
    UnreadableRawHookFile,
)
from rulepack.core.ports import HookSettingsReader


class FileHookSettingsReader(HookSettingsReader):
    """Hook files in the project and home directories."""

    def discover_raw_hook_files(
        self, *, project: Path, home: Path
    ) -> list[RawHookFileRead]:
        hook_files: list[RawHookFileRead] = []
        for harness in HARNESS_SETUPS:
            paths, others = self._split_scope_paths(
                harness=harness, user_scope=False, project=project, home=home
            )
            unique: dict[Path, Path] = {}
            for path in (*paths, *others):
                # Two names can reach one file, which is then read under the first.
                unique.setdefault(path.resolve(), path)
            hook_files.extend(
                self._read_hook_file(harness=harness, path=path)
                for path in unique.values()
                if path.is_file()
            )
        return hook_files

    def read_raw_scopes(
        self, *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[RawHookFileRead], list[RawHookFileRead]]:
        paths, others = self._split_scope_paths(
            harness=harness, user_scope=user_scope, project=project, home=home
        )
        return (
            [self._read_hook_file(harness=harness, path=path) for path in paths],
            [self._read_hook_file(harness=harness, path=path) for path in others],
        )

    @staticmethod
    def _read_hook_file(*, harness: HarnessSetup, path: Path) -> RawHookFileRead:
        """One hook file, empty when missing, or the reason it cannot be read."""
        try:
            content = b""
            with contextlib.suppress(FileNotFoundError):
                content = path.read_bytes()
        except OSError as error:
            return UnreadableRawHookFile(harness=harness, path=path, error=error)
        return RawHookFile(harness=harness, path=path, content=content)

    @staticmethod
    def _split_scope_paths(
        *, harness: HarnessSetup, user_scope: bool, project: Path, home: Path
    ) -> tuple[list[Path], list[Path]]:
        """The files of the chosen scope, then those only the other scope reaches."""
        project_paths = [project / name for name in harness.project_files]
        user_paths = [home / name for name in harness.user_files]
        paths, others = (
            (user_paths, project_paths) if user_scope else (project_paths, user_paths)
        )
        # A project that is the home directory reaches the same files in both scopes.
        resolved = {path.resolve() for path in paths}
        return paths, [path for path in others if path.resolve() not in resolved]
