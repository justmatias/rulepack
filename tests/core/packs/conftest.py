from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.storage.fake import FakeSourceCatalogStore
from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import (
    PackReference,
    PackSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.packs import Lock, LockEntry, SourceCatalog, SourceRefs
from rulepack.core.ports import PackPorts
from tests.helpers.integration import PROJECT_STORE

from .helpers import COMMITS, WriteTeamConfig

TEAM_URL = "https://example.invalid/team.git"


@pytest.fixture
def rewrite_path_config(path_consumer: Path) -> Callable[..., None]:
    def rewrite(*, old: str, new: str, append: str = "") -> None:
        config = path_consumer / ".rulepack.toml"
        config.write_text(
            config.read_text(encoding="utf-8").replace(old, new) + append,
            encoding="utf-8",
        )

    return rewrite


@pytest.fixture
def fake_sources(tmp_path: Path) -> FakeSourceVcs:
    """A source at `v1.0.0`, with a newer `v1.1.0` tag."""
    return FakeSourceVcs(
        refs=SourceRefs(branches={"main"}, tags={"v1.0.0", "v1.1.0"}),
        commits={"v1.0.0": "0" * 40, "v1.1.0": "1" * 40},
        root=tmp_path,
    )


@pytest.fixture
def fake_pack_ports(
    *,
    fake_sources: FakeSourceVcs,
    listed_catalog: SourceCatalog,
) -> PackPorts:
    return PackPorts(
        projects=PROJECT_STORE,
        sources=fake_sources,
        catalogs=FakeSourceCatalogStore(listed_catalog),
    )


@pytest.fixture
def build_config(tmp_path: Path) -> Callable[[PackSource], ResolvedConfig]:
    """A config that selects team/core from the given source."""

    def build(source: PackSource) -> ResolvedConfig:
        return ResolvedConfig(
            root=tmp_path,
            git_root=None,
            file=None,
            lock_file=tmp_path / "rulepack.lock",
            values=ProjectConfig(
                packs=[PackReference(source="team", name="core")],
                sources={"team": source},
            ),
        )

    return build


@pytest.fixture
def write_team_config(tmp_path: Path) -> WriteTeamConfig:
    """Write and resolve a config selecting team/core from a git source."""

    def write(ref: str, *, extra: str = "") -> ResolvedConfig:
        (tmp_path / ".rulepack.toml").write_text(
            'packs = ["team/core"]\n\n[sources.team]\n'
            f'git = "{TEAM_URL}"\nref = "{ref}"\n{extra}',
            encoding="utf-8",
        )
        return PROJECT_STORE.resolve_config(start=tmp_path)

    return write


@pytest.fixture
def lock_team(tmp_path: Path) -> Callable[..., None]:
    """Pin the given sources of the team repository in the project's lock."""

    def lock(**pins: tuple[str, str]) -> None:
        PROJECT_STORE.write_lock(
            tmp_path / "rulepack.lock",
            Lock(
                sources={
                    name: LockEntry(git=TEAM_URL, ref=ref, commit=commit)
                    for name, (ref, commit) in pins.items()
                }
            ),
        )

    return lock


@pytest.fixture
def read_project_bytes(tmp_path: Path) -> Callable[[], list[bytes]]:
    """The config and lock files as they are on disk."""

    def read() -> list[bytes]:
        return [
            path.read_bytes() if path.is_file() else b""
            for path in (tmp_path / ".rulepack.toml", tmp_path / "rulepack.lock")
        ]

    return read


@pytest.fixture
def upgrade_ports(
    *, fake_pack_ports: PackPorts, fake_sources: FakeSourceVcs
) -> Callable[[set[str]], PackPorts]:
    """Ports whose source has branch `main`, the given tags and `COMMITS`."""

    def build(tags: set[str]) -> PackPorts:
        sources = replace(
            fake_sources,
            refs=SourceRefs(branches={"main"}, tags=tags),
            commits=COMMITS,
        )
        return replace(fake_pack_ports, sources=sources)

    return build
