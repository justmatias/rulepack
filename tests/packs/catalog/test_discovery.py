import shutil
from pathlib import Path

import pytest

from rulepack.config import ConfigError
from rulepack.packs.catalog import discovery


def test_discover_source_checks_fails_when_two_source_files_define_the_same_check(
    source_work: Path,
) -> None:
    rules = source_work / "lint" / "rules"
    shutil.copy(rules / "sample-error.yml", rules / "copy.yml")

    with pytest.raises(ConfigError) as error:
        discovery.discover_source_checks(source_work)

    assert "duplicate check id 'sample-error'" in str(error.value)


def test_discover_source_checks_ignores_an_empty_document_when_in_a_pack_rule_file(
    source_work: Path,
) -> None:
    rule = source_work / "lint" / "rules" / "sample-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "---\n", encoding="utf-8")

    discovered = discovery.discover_source_checks(source_work)

    assert list(discovered.checks) == ["sample-error"]


def test_discover_source_checks_rejects_the_rule_directory_when_it_escapes_the_source(
    source_work: Path,
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../../outside]\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError) as error:
        discovery.discover_source_checks(source_work)

    assert str(error.value) == f"{source_work}: ruleDir escapes the source"


@pytest.mark.usefixtures("_link_source_sgconfig_outside")
def test_discover_source_checks_rejects_sgconfig_when_it_links_outside_the_source(
    source_work: Path,
) -> None:
    with pytest.raises(ConfigError) as error:
        discovery.discover_source_checks(source_work)

    assert str(error.value) == f"{source_work}: sgconfig escapes the source"


def test_discover_source_checks_fails_when_sgconfig_is_invalid(
    source_work: Path,
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: 1\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError) as error:
        discovery.discover_source_checks(source_work)

    assert "sgconfig.yml" in str(error.value)
    assert "ruleDirs" in str(error.value)
