from pathlib import Path

from pydantic import Field

from rulepack.config import GitSource, PackSource, ResolvedConfig
from rulepack.packs.catalog import load_manifest
from rulepack.utils import StrictModel

from .fetch import fetch_commit
from .lock import Lock


class ResolvedSource(StrictModel):
    root: Path = Field(description="Folder holding the source's files.")
    commit: str | None = Field(
        default=None, description="The locked commit, or None for a path source."
    )


def resolve_source(*, name: str, source: PackSource, lock: Lock) -> ResolvedSource:
    if not isinstance(source, GitSource):
        return ResolvedSource(root=source.path)
    entry = lock.pin_for(name, source)
    return ResolvedSource(
        root=fetch_commit(entry.git, entry.commit), commit=entry.commit
    )


class SourceDescription(StrictModel):
    git: str | None = Field(
        default=None, description="Git URL or path; None for a path source."
    )
    ref: str | None = Field(
        default=None, description="Branch, tag or commit; None for a path source."
    )
    path: str | None = Field(
        default=None, description="Source folder; None for a git source."
    )
    commit: str | None = Field(
        description="The locked commit, or None for a path source."
    )
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )


def describe_sources(
    config: ResolvedConfig, lock: Lock
) -> dict[str, SourceDescription]:
    described: dict[str, SourceDescription] = {}
    for name, source in sorted(config.values.sources.items()):
        resolved = resolve_source(name=name, source=source, lock=lock)
        manifest = load_manifest(resolved.root)
        described[name] = SourceDescription(
            **source.model_dump(mode="json"),
            commit=resolved.commit,
            packs={
                pack: list(manifest.packs[pack].checks)
                for pack in sorted(manifest.packs)
            },
        )
    return described
