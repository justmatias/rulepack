from pathlib import Path

import pytest

from rulepack.config import ConfigError
from rulepack.packs.catalog import read_manifest


@pytest.mark.usefixtures("_remove_manifest")
def test_read_manifest_fails_when_the_source_has_no_manifest(
    source_work: Path,
) -> None:
    with pytest.raises(ConfigError) as error:
        read_manifest(source_work)

    assert str(error.value) == f"{source_work} has no packs.toml"


def test_read_manifest_fails_when_packs_toml_is_invalid(source_work: Path) -> None:
    (source_work / "packs.toml").write_text("[packs\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        read_manifest(source_work)

    assert "packs.toml" in str(error.value)
    assert "invalid TOML" in str(error.value)


def test_read_manifest_fails_when_a_pack_is_named_like_the_all_packs_marker(
    source_work: Path,
) -> None:
    assert "*" not in read_manifest(source_work).packs
    (source_work / "packs.toml").write_text(
        '[packs."*"]\nchecks = []\n', encoding="utf-8"
    )

    with pytest.raises(ConfigError, match=r"a pack cannot be named '\*'"):
        read_manifest(source_work)


@pytest.mark.usefixtures("_link_manifest_outside")
def test_read_manifest_fails_when_packs_toml_escapes_the_source(
    source_work: Path,
) -> None:
    with pytest.raises(ConfigError) as error:
        read_manifest(source_work)

    assert str(error.value) == f"{source_work}: packs.toml escapes the source"


@pytest.mark.usefixtures("_link_manifest_to_itself")
def test_read_manifest_fails_when_packs_toml_links_to_itself(
    source_work: Path,
) -> None:
    with pytest.raises(ConfigError) as error:
        read_manifest(source_work)

    assert str(error.value) == f"{source_work} has no packs.toml"
