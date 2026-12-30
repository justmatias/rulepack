from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine import AstGrepEngine
from rulepack.adapters.storage import FilesystemCatalogStore
from rulepack.adapters.vcs import GitSourceVcs
from rulepack.core.ports import PackDeps, RuleEngine, SourceCatalogStore, SourceVcs
from tests.helpers.integration import PROJECT_STORE


@pytest.fixture
def catalog_directory(cache_directory: Path) -> Path:
    return cache_directory.parent / "catalogs"


@pytest.fixture
def list_catalog_entries(catalog_directory: Path) -> Callable[[], list[Path]]:
    return lambda: sorted(catalog_directory.glob("*.json"))


@pytest.fixture
def source_vcs() -> SourceVcs:
    return GitSourceVcs()


@pytest.fixture
def rule_engine() -> RuleEngine:
    return AstGrepEngine()


@pytest.fixture
def catalog_store(rule_engine: RuleEngine) -> SourceCatalogStore:
    return FilesystemCatalogStore(load_engine=lambda: rule_engine)


@pytest.fixture
def pack_deps(source_vcs: SourceVcs, catalog_store: SourceCatalogStore) -> PackDeps:
    return PackDeps(projects=PROJECT_STORE, sources=source_vcs, catalogs=catalog_store)
