import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.vcs import GitSourceAdapter
from rulepack.core.errors import ConfigError
from rulepack.core.models.packs import SourceCatalog
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import PackPorts, SourceCatalogStore
from tests.helpers.integration import PROJECT_STORE


def test_load_cached_source_catalog_does_not_reread_rules_when_the_entry_is_warm(
    *,
    source_work: Path,
    load_cached_source: Callable[..., SourceCatalog],
    write_broken_source_rule: Callable[[], None],
    list_catalog_entries: Callable[[], list[Path]],
    catalog_store: SourceCatalogStore,
) -> None:
    assert not list_catalog_entries()
    built = load_cached_source()
    assert len(list_catalog_entries()) == 1

    write_broken_source_rule()

    assert load_cached_source() == built
    with pytest.raises(ConfigError):
        catalog_store.load_path_catalog(source_work)


def test_load_cached_source_catalog_rebuilds_when_the_key_changes(
    *,
    load_cached_source: Callable[..., SourceCatalog],
    write_broken_source_rule: Callable[[], None],
    list_catalog_entries: Callable[[], list[Path]],
    change_catalog_key: Callable[[], None],
) -> None:
    load_cached_source()
    entries = list_catalog_entries()
    write_broken_source_rule()
    assert load_cached_source().discovered.checks

    change_catalog_key()

    with pytest.raises(ConfigError):
        load_cached_source()
    assert list_catalog_entries() == entries


@pytest.mark.usefixtures("_write_unstorable_metadata")
def test_load_cached_source_catalog_stores_nothing_when_json_would_change_it(
    *,
    load_cached_source: Callable[..., SourceCatalog],
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    assert not list_catalog_entries()

    catalog = load_cached_source()

    assert list(catalog.discovered.checks) == ["sample-error"]
    assert not list_catalog_entries()


@pytest.mark.usefixtures("_keep_two_catalog_entries")
def test_load_cached_source_catalog_prunes_the_least_recently_used_entry_when_full(
    *,
    load_cached_source: Callable[..., SourceCatalog],
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    load_cached_source(commit="1" * 40)
    [first] = list_catalog_entries()
    load_cached_source(commit="2" * 40)
    [second] = set(list_catalog_entries()) - {first}
    os.utime(first, (1000, 1000))
    os.utime(second, (2000, 2000))

    load_cached_source(commit="1" * 40)
    load_cached_source(commit="3" * 40)

    remaining = list_catalog_entries()
    assert len(remaining) == 2
    assert first in remaining
    assert second not in remaining


def test_load_pack_checks_reads_a_path_source_again_when_it_is_edited(
    *,
    path_consumer: Path,
    source_work: Path,
    list_catalog_entries: Callable[[], list[Path]],
    pack_ports: PackPorts,
) -> None:
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    before = load_pack_checks(config=config, ports=pack_ports)[
        "sample-error"
    ].document.body
    rule = source_work / "lint" / "rules" / "sample-error.yml"

    rule.write_text(
        rule.read_text(encoding="utf-8").replace("Sample error", "Edited"),
        encoding="utf-8",
    )

    after = load_pack_checks(config=config, ports=pack_ports)[
        "sample-error"
    ].document.body
    assert str(before["message"]).startswith("Sample error")
    assert str(after["message"]).startswith("Edited")
    assert not list_catalog_entries()


def test_load_cached_source_catalog_rebuilds_the_entry_when_it_is_damaged(
    *,
    load_cached_source: Callable[..., SourceCatalog],
    list_catalog_entries: Callable[[], list[Path]],
    damage_entry: Callable[[Path], None],
) -> None:
    built = load_cached_source()
    [entry] = list_catalog_entries()
    stored = entry.read_bytes()

    damage_entry(entry)

    assert not entry.exists() or entry.read_bytes() != stored
    assert load_cached_source() == built
    assert entry.read_bytes() == stored


@pytest.mark.usefixtures("_write_file_at_catalog_directory")
def test_load_cached_source_catalog_returns_checks_when_the_cache_cannot_be_written(
    *,
    load_cached_source: Callable[..., SourceCatalog],
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    catalog = load_cached_source()

    assert list(catalog.discovered.checks) == ["sample-error"]
    assert not list_catalog_entries()


def test_load_pack_checks_fetches_the_locked_commits_when_the_cache_is_cold(
    *,
    tmp_path: Path,
    two_source_consumer: Path,
    cache_directory: Path,
    pack_ports: PackPorts,
) -> None:
    config = PROJECT_STORE.resolve_config(start=two_source_consumer)
    cache_directory.rename(tmp_path / "evicted-cache")
    assert not cache_directory.exists()

    checks = load_pack_checks(
        config=config,
        # A new adapter, as the next command has: the locking one remembers its clones.
        ports=replace(pack_ports, sources=GitSourceAdapter()),
    )

    assert set(checks) == {"sample-error", "sample-warning"}
    assert len(list(cache_directory.iterdir())) == 2
