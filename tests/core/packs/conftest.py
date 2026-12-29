from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore, FakeSourceCatalogStore
from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import (
    PackReference,
    PackSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.packs import SourceCatalog, SourceRefs
from rulepack.core.ports import PackPorts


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
def fake_projects() -> FakeProjectStore:
    return FakeProjectStore()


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
    fake_projects: FakeProjectStore,
    fake_sources: FakeSourceVcs,
    listed_catalog: SourceCatalog,
) -> PackPorts:
    return PackPorts(
        projects=fake_projects,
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
