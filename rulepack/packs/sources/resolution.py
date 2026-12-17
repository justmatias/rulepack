from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ConfigError,
    GitSource,
    PackSource,
    ResolvedConfig,
    StrictModel,
)
from rulepack.packs.catalog import load_manifest

from .fetch import fetch_commit
from .lock import Lock


class ResolvedSource(StrictModel):
    root: Path
    commit: str | None = None


def resolve_source(*, name: str, source: PackSource, lock: Lock) -> ResolvedSource:
    if not isinstance(source, GitSource):
        return ResolvedSource(root=source.path)
    entry = lock.pin_for(name, source)
    return ResolvedSource(
        root=fetch_commit(entry.git, entry.commit), commit=entry.commit
    )


class SourceArgument(GitSource):
    name: str


class SourceDescription(StrictModel):
    git: str | None = None
    ref: str | None = None
    path: str | None = None
    commit: str | None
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


def configure_sources(
    config: ResolvedConfig, arguments: list[SourceArgument]
) -> ResolvedConfig:
    sources = config.values.sources.copy()
    for argument in arguments:
        source = GitSource(git=argument.git, ref=argument.ref)
        existing = sources.setdefault(argument.name, source)
        if existing != source:
            raise ConfigError(
                f"source {argument.name!r} is already configured differently"
            )
    return config.model_copy(
        update={"values": config.values.model_copy(update={"sources": sources})}
    )
