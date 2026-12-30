from collections.abc import Iterable
from dataclasses import dataclass
from itertools import chain, takewhile
from pathlib import Path

from rulepack.adapters.runtime import write_text_atomically
from rulepack.core.models.config import (
    CHECKS_DIR_NAME,
    CONFIG_FILE_NAME,
    LOCK_FILE_NAME,
    PackSource,
    PathSource,
    ProjectConfig,
    ProjectLocation,
    ResolvedConfig,
)
from rulepack.core.models.packs import Lock
from rulepack.core.ports import ProjectStore

from .toml import read_toml_model

# Only the two writers import tomlkit, so other commands never load it.
# pylint: disable=import-outside-toplevel
LOCK_HEADER = "# Written by `rulepack packs lock`. Commit this file.\n\n"


@dataclass(frozen=True, slots=True)
class FilesystemProjectStore(ProjectStore):
    """A project on the local file system."""

    def locate(self, start: Path) -> ProjectLocation:
        git_root = self._find_git_root(start)
        config_file = self._find_config_path(start, git_root)
        return ProjectLocation(
            root=config_file.parent if config_file else (git_root or start),
            config_file=config_file,
            git_root=git_root,
        )

    def resolve_config(self, *, start: Path | None = None) -> ResolvedConfig:
        project = self.locate((start or Path.cwd()).resolve())
        root, config_file = project.root, project.config_file

        project_config = (
            read_toml_model(config_file, ProjectConfig)
            if config_file
            else ProjectConfig()
        )
        sources = {
            name: self._resolve_source_path(source, root)
            for name, source in project_config.sources.items()
        }

        return ResolvedConfig(
            root=root,
            git_root=project.git_root,
            file=config_file,
            lock_file=root / LOCK_FILE_NAME,
            values=project_config.model_copy(update={"sources": sources}),
        )

    def find_user_rules(self) -> Path | None:
        directory = Path.home() / ".config" / "rulepack" / CHECKS_DIR_NAME / "rules"
        return directory if directory.is_dir() else None

    def filter_existing_files(self, paths: Iterable[Path]) -> list[Path]:
        resolved = dict.fromkeys(path.resolve() for path in paths)
        return [path for path in resolved if path.is_file()]

    def read_source_lines(self, path: Path) -> list[str]:
        try:
            return path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def read_lock(self, path: Path) -> Lock:
        if not path.is_file():
            return Lock()
        return read_toml_model(path, Lock)

    def write_lock(self, path: Path, lock: Lock) -> None:
        import tomlkit

        ordered = Lock(sources=dict(sorted(lock.sources.items())))
        text = LOCK_HEADER + tomlkit.dumps(ordered.model_dump())
        write_text_atomically(path=path, text=text)

    def update_config_refs(
        self, *, config: ResolvedConfig, refs: dict[str, str]
    ) -> None:
        import tomlkit

        path = config.file or config.root / CONFIG_FILE_NAME
        text = path.read_bytes().decode("utf-8")
        prefix = "\ufeff" if text.startswith("\ufeff") else ""
        document = tomlkit.parse(text.removeprefix(prefix))
        for name, ref in refs.items():
            document["sources"][name]["ref"] = ref
        write_text_atomically(path=path, text=prefix + document.as_string())

    def init_project(self, *, root: Path, local_checks: bool) -> list[Path]:
        config_path = root / CONFIG_FILE_NAME
        if self.resolve_config(start=root).file is not None or config_path.exists(
            follow_symlinks=False
        ):
            return []
        targets: list[tuple[Path, str]] = [
            (
                config_path,
                "# Run rulepack config to see the resolved settings.\n",
            ),
        ]
        if local_checks:
            targets.append((root / CHECKS_DIR_NAME / "rules" / ".gitkeep", ""))
        created: list[Path] = []
        for path, content in targets:
            if path.exists(follow_symlinks=False):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as stream:
                stream.write(content)
            created.append(path)
        return created

    @staticmethod
    def _find_git_root(start: Path) -> Path | None:
        """The nearest ancestor directory containing `.git`, or None."""
        return next(
            (
                directory
                for directory in (start, *start.parents)
                if (directory / ".git").exists()
            ),
            None,
        )

    @staticmethod
    def _find_config_path(start: Path, git_root: Path | None) -> Path | None:
        """The nearest config, without looking above the git root."""
        boundary = git_root or start
        directories = chain((start,), start.parents)
        for directory in takewhile(
            lambda path: path.is_relative_to(boundary), directories
        ):
            candidate = directory / CONFIG_FILE_NAME
            if candidate.is_file():
                return candidate
        return None

    @staticmethod
    def _resolve_source_path(source: PackSource, root: Path) -> PackSource:
        """A path source with `~` expanded and a relative path started from `root`."""
        if not isinstance(source, PathSource):
            return source
        path = root / source.path.expanduser()
        return source.model_copy(update={"path": path})
