from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import (
    GitSource,
    PackOverrides,
    PackSource,
    ResolvedConfig,
)
from rulepack.core.models.packs import (
    Lock,
    LockEntry,
    SourceCatalog,
    SourceRefs,
)
from rulepack.core.ports import PackDeps

from .helpers import COMMITS, WriteTeamConfig

TEAM_URL = "https://example.invalid/team.git"


@pytest.fixture
def build_path_pack_deps(
    *,
    project_root: Path,
    make_source_catalog: Callable[..., SourceCatalog],
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
) -> Callable[..., PackDeps]:
    def build(
        *,
        packs: dict[str, list[str]],
        checks: tuple[str, ...] = ("sample-error", "sample-warning"),
    ) -> PackDeps:
        catalog = make_source_catalog(
            root=project_root / "source", packs=packs, checks=checks
        )
        return pack_deps_for(catalog)

    return build


@pytest.fixture
def build_path_config(
    *, make_team_config: Callable[..., ResolvedConfig]
) -> Callable[..., ResolvedConfig]:
    def build(
        *,
        packs: list[str] | None = None,
        pack_overrides: PackOverrides | None = None,
    ) -> ResolvedConfig:
        return make_team_config(
            packs=["team/python-core"] if packs is None else packs,
            pack_overrides=pack_overrides,
        )

    return build


@pytest.fixture
def write_team_config(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    make_team_config: Callable[..., ResolvedConfig],
) -> WriteTeamConfig:
    def write(
        *,
        ref: str,
        extra_sources: dict[str, PackSource] | None = None,
        pack_overrides: PackOverrides | None = None,
    ) -> ResolvedConfig:
        config = make_team_config(
            packs=["team/core"],
            source=GitSource(git=TEAM_URL, ref=ref),
            extra_sources=extra_sources,
            pack_overrides=pack_overrides,
        )
        fake_projects.configs[project_root] = config
        return config

    return write


@pytest.fixture
def lock_team(
    project_root: Path, fake_projects: FakeProjectStore
) -> Callable[..., None]:
    def lock(**pins: tuple[str, str]) -> None:
        fake_projects.locks[project_root / "rulepack.lock"] = Lock(
            sources={
                name: LockEntry(git=TEAM_URL, ref=ref, commit=commit)
                for name, (ref, commit) in pins.items()
            }
        )

    return lock


@pytest.fixture
def upgrade_deps(
    *, fake_pack_deps: PackDeps, fake_sources: FakeSourceVcs
) -> Callable[[set[str]], PackDeps]:
    def build(tags: set[str]) -> PackDeps:
        sources = replace(
            fake_sources,
            refs=SourceRefs(branches={"main"}, tags=tags),
            commits=COMMITS,
        )
        return replace(fake_pack_deps, sources=sources)

    return build
