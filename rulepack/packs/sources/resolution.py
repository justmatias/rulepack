from pathlib import Path

from pydantic import Field

from rulepack.core.models.config import (
    GitSource,
    PackSource,
    PathSource,
    ResolvedConfig,
)
from rulepack.core.models.packs import (
    GitSourceDescription,
    Lock,
    PathSourceDescription,
    SourceCatalog,
    SourceDescription,
)
from rulepack.core.ports import RuleEngine, SourceVcs
from rulepack.core.shared import CommitHash, StrictModel, redact_credentials
from rulepack.packs.catalog import (
    load_cached_source_catalog,
    load_source_catalog,
    read_manifest,
)


class ResolvedGitSource(StrictModel):
    root: Path = Field(description="Folder holding the source's files.")
    url: str = Field(description="Git URL or path.")
    commit: CommitHash = Field(description="The locked commit.")

    def load_catalog(self, *, engine: RuleEngine) -> SourceCatalog:
        return load_cached_source_catalog(
            root=self.root, url=self.url, commit=self.commit, engine=engine
        )


class ResolvedPathSource(StrictModel):
    root: Path = Field(description="Folder holding the source's files.")

    def load_catalog(self, *, engine: RuleEngine) -> SourceCatalog:
        return load_source_catalog(root=self.root, engine=engine)


def resolve_git_source(
    *, name: str, source: GitSource, lock: Lock, vcs: SourceVcs
) -> ResolvedGitSource:
    entry = lock.pin_for(name, source)
    return ResolvedGitSource(
        root=vcs.fetch_commit(entry.git, entry.commit),
        url=entry.git,
        commit=entry.commit,
    )


def resolve_source(
    *, name: str, source: PackSource, lock: Lock, vcs: SourceVcs
) -> ResolvedGitSource | ResolvedPathSource:
    match source:
        case GitSource():
            return resolve_git_source(name=name, source=source, lock=lock, vcs=vcs)
        case PathSource():  # pragma: no branch
            return ResolvedPathSource(root=source.path)


def list_pack_check_ids(root: Path) -> dict[str, list[str]]:
    manifest = read_manifest(root)
    return {pack: list(manifest.packs[pack].checks) for pack in sorted(manifest.packs)}


def describe_source(
    *, name: str, source: PackSource, lock: Lock, vcs: SourceVcs
) -> SourceDescription:
    match source:
        case GitSource():
            resolved = resolve_git_source(name=name, source=source, lock=lock, vcs=vcs)
            return GitSourceDescription(
                git=redact_credentials(source.git),
                ref=source.ref,
                commit=resolved.commit,
                packs=list_pack_check_ids(resolved.root),
            )
        case PathSource():  # pragma: no branch
            return PathSourceDescription(
                path=str(source.path), packs=list_pack_check_ids(source.path)
            )


def describe_sources(
    *, config: ResolvedConfig, lock: Lock, vcs: SourceVcs
) -> dict[str, SourceDescription]:
    return {
        name: describe_source(name=name, source=source, lock=lock, vcs=vcs)
        for name, source in sorted(config.values.sources.items())
    }
