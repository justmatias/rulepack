from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore, FakeSourceCatalogStore
from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import (
    GitSource,
    PackOverrides,
    PackReference,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.packs import (
    Lock,
    LockEntry,
    Manifest,
    ManifestPack,
    SourceCatalog,
    SourceChecks,
    SourceRefs,
)
from rulepack.core.ports import PackDeps
from tests.helpers.pure import build_rule_document

from .helpers import COMMITS, WriteTeamConfig

TEAM_URL = "https://example.invalid/team.git"


@pytest.fixture
def build_path_pack_deps(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    fake_sources: FakeSourceVcs,
) -> Callable[..., PackDeps]:
    def build(
        *,
        packs: dict[str, list[str]],
        checks: tuple[str, ...] = ("sample-error", "sample-warning"),
    ) -> PackDeps:
        catalog = SourceCatalog(
            root=project_root / "source",
            manifest=Manifest(
                packs={name: ManifestPack(checks=ids) for name, ids in packs.items()}
            ),
            discovered=SourceChecks(
                checks={check_id: build_rule_document(check_id) for check_id in checks},
                test_directories=(),
            ),
        )
        return PackDeps(
            projects=fake_projects,
            sources=fake_sources,
            catalogs=FakeSourceCatalogStore(catalog),
        )

    return build


@pytest.fixture
def build_path_config(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
) -> Callable[..., ResolvedConfig]:
    def build(
        *,
        packs: list[str] | None = None,
        pack_overrides: PackOverrides | None = None,
    ) -> ResolvedConfig:
        selected = ["team/python-core"] if packs is None else packs
        return make_config(
            values=ProjectConfig(
                packs=[PackReference.parse(ref) for ref in selected],
                sources={"team": PathSource(path=project_root / "source")},
                pack_overrides=pack_overrides or PackOverrides(),
            )
        )

    return build


@pytest.fixture
def write_team_config(
    *,
    project_root: Path,
    fake_projects: FakeProjectStore,
    make_config: Callable[..., ResolvedConfig],
) -> WriteTeamConfig:
    def write(
        *,
        ref: str,
        extra_sources: dict[str, GitSource] | None = None,
        pack_overrides: PackOverrides | None = None,
    ) -> ResolvedConfig:
        config = make_config(
            values=ProjectConfig(
                packs=[PackReference.parse("team/core")],
                sources={
                    "team": GitSource(git=TEAM_URL, ref=ref),
                    **(extra_sources or {}),
                },
                pack_overrides=pack_overrides or PackOverrides(),
            )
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
