from pathlib import Path
from typing import ClassVar

from pydantic import Field

from rulepack.config import GitSource, PackSource, PathSource, ResolvedConfig
from rulepack.packs.catalog import (
    CommitHash,
    SourceCatalog,
    load_cached_source_catalog,
    read_manifest,
)
from rulepack.utils import StrictModel

from .fetch import fetch_commit
from .lock import Lock


class ResolvedGitSource(StrictModel):
    root: Path = Field(description="Folder holding the source's files.")
    url: str = Field(description="Git URL or path.")
    commit: CommitHash = Field(description="The locked commit.")

    def load_catalog(self) -> SourceCatalog:
        return load_cached_source_catalog(
            root=self.root, url=self.url, commit=self.commit
        )


class ResolvedPathSource(StrictModel):
    root: Path = Field(description="Folder holding the source's files.")
    commit: ClassVar[None] = None

    def load_catalog(self) -> SourceCatalog:
        return SourceCatalog.load(self.root)


def resolve_git_source(
    *, name: str, source: GitSource, lock: Lock
) -> ResolvedGitSource:
    entry = lock.pin_for(name, source)
    return ResolvedGitSource(
        root=fetch_commit(entry.git, entry.commit),
        url=entry.git,
        commit=entry.commit,
    )


def resolve_source(
    *, name: str, source: PackSource, lock: Lock
) -> ResolvedGitSource | ResolvedPathSource:
    match source:
        case GitSource():
            return resolve_git_source(name=name, source=source, lock=lock)
        case PathSource():  # pragma: no branch
            return ResolvedPathSource(root=source.path)


class GitSourceDescription(StrictModel):
    git: str = Field(description="Git URL or path.")
    ref: str = Field(description="Branch, tag or commit.")
    commit: CommitHash = Field(description="The locked commit.")
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )

    @property
    def location(self) -> str:
        return f"{self.git}@{self.ref} ({self.commit})"


class PathSourceDescription(StrictModel):
    path: str = Field(description="Source folder.")
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )

    @property
    def location(self) -> str:
        return self.path


SourceDescription = GitSourceDescription | PathSourceDescription


def list_pack_check_ids(root: Path) -> dict[str, list[str]]:
    manifest = read_manifest(root)
    return {pack: list(manifest.packs[pack].checks) for pack in sorted(manifest.packs)}


def describe_source(*, name: str, source: PackSource, lock: Lock) -> SourceDescription:
    match source:
        case GitSource():
            resolved = resolve_git_source(name=name, source=source, lock=lock)
            return GitSourceDescription(
                git=source.git,
                ref=source.ref,
                commit=resolved.commit,
                packs=list_pack_check_ids(resolved.root),
            )
        case PathSource():  # pragma: no branch
            return PathSourceDescription(
                path=str(source.path), packs=list_pack_check_ids(source.path)
            )


def describe_sources(
    config: ResolvedConfig, lock: Lock
) -> dict[str, SourceDescription]:
    return {
        name: describe_source(name=name, source=source, lock=lock)
        for name, source in sorted(config.values.sources.items())
    }
