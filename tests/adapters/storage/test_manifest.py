from pathlib import Path

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.ports import SourceCatalogStore


@pytest.mark.usefixtures("_remove_manifest")
def test_read_manifest_fails_when_the_source_has_no_manifest(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert str(error.value) == f"{source_work} has no packs.toml"


def test_read_manifest_fails_when_packs_toml_is_invalid(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    (source_work / "packs.toml").write_text("[packs\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert "packs.toml" in str(error.value)
    assert "invalid TOML" in str(error.value)


def test_read_manifest_fails_when_a_pack_is_named_like_the_all_packs_marker(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    assert "*" not in catalog_store.read_manifest(source_work).packs
    (source_work / "packs.toml").write_text(
        '[packs."*"]\nchecks = []\n', encoding="utf-8"
    )

    with pytest.raises(ConfigError, match=r"a pack cannot be named '\*'"):
        catalog_store.read_manifest(source_work)


@pytest.mark.usefixtures("_link_manifest_outside")
def test_read_manifest_fails_when_packs_toml_escapes_the_source(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert str(error.value) == f"{source_work}: packs.toml escapes the source"


@pytest.mark.usefixtures("_link_manifest_to_itself")
def test_read_manifest_fails_when_packs_toml_links_to_itself(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert str(error.value) == f"{source_work} has no packs.toml"


@pytest.mark.usefixtures("_write_invalid_pack_manifest")
def test_read_manifest_names_the_pack_when_its_name_is_invalid(
    *, bad_pack_name: str, source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert "packs.toml" in str(error.value)
    assert repr(bad_pack_name) in str(error.value)


def test_read_manifest_fails_when_packs_toml_is_not_utf8(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    manifest = source_work / "packs.toml"
    invalid = b"\xff"
    manifest.write_bytes(invalid)

    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert str(error.value) == f"{manifest}: expected UTF-8 encoded TOML"
    assert manifest.read_bytes() == invalid


def test_read_manifest_fails_when_a_field_has_the_wrong_type(
    source_work: Path, catalog_store: SourceCatalogStore
) -> None:
    manifest = source_work / "packs.toml"
    manifest.write_text("private = 1\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        catalog_store.read_manifest(source_work)

    assert str(error.value) == f"{manifest}: private: Input should be a valid list"
