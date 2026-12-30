import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine import ChecksRoot, read_rule_test_documents
from rulepack.core.errors import ConfigError
from rulepack.core.models.lint import StepPassed
from rulepack.core.ports import RuleEngine
from tests.helpers.integration import write_user_rule
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST


def test_discover_source_checks_fails_when_two_source_files_define_the_same_check(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    rules = source_work / "lint" / "rules"
    shutil.copy(rules / "sample-error.yml", rules / "copy.yml")

    with pytest.raises(ConfigError) as error:
        rule_engine.discover_source_checks(root=source_work)

    assert "duplicate check id 'sample-error'" in str(error.value)


def test_discover_source_checks_ignores_an_empty_document_when_in_a_pack_rule_file(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    rule = source_work / "lint" / "rules" / "sample-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "---\n", encoding="utf-8")

    discovered = rule_engine.discover_source_checks(root=source_work).checks

    assert list(discovered.checks) == ["sample-error"]


def test_discover_source_checks_rejects_the_rule_directory_when_it_escapes_the_source(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../../outside]\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError) as error:
        rule_engine.discover_source_checks(root=source_work)

    assert str(error.value) == f"{source_work}: ruleDir escapes the source"


@pytest.mark.usefixtures("_link_source_sgconfig_outside")
def test_discover_source_checks_rejects_sgconfig_when_it_links_outside_the_source(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    with pytest.raises(ConfigError) as error:
        rule_engine.discover_source_checks(root=source_work)

    assert str(error.value) == f"{source_work}: sgconfig escapes the source"


def test_discover_source_checks_fails_when_sgconfig_is_invalid(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: 1\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError) as error:
        rule_engine.discover_source_checks(root=source_work)

    assert "sgconfig.yml" in str(error.value)
    assert "ruleDirs" in str(error.value)


@pytest.mark.usefixtures("_nest_rule_test_folders")
def test_read_rule_test_documents_reads_a_file_once_when_two_test_folders_reach_it(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    nested = source_work / "lint" / "rule-tests" / "nested" / "sample-error-test.yml"
    source = rule_engine.discover_source_checks(root=source_work)

    with patch(
        "rulepack.adapters.engine.ast_grep.discovery.read_rule_test_documents",
        wraps=read_rule_test_documents,
    ) as read:
        documents = list(source.read_rule_test_documents())

    assert [document.id for document in documents] == ["sample-error"]
    assert [call.args[0] for call in read.call_args_list].count(nested.resolve()) == 1


def test_read_user_checks_ignores_an_empty_document_when_in_a_personal_rule_file(
    user_home: Path, rule_engine: RuleEngine
) -> None:
    write_user_rule(user_home=user_home, rule_id="personal-error")
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rule = rules / "personal-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "\n---\n", encoding="utf-8")

    [documents] = rule_engine.read_user_checks(rules)

    assert [document.id for document in documents] == ["personal-error"]


@pytest.mark.parametrize(
    "rule_test",
    ["id: [unclosed\n", INVERTED_SAMPLE_ERROR_TEST],
    ids=["malformed", "failing"],
)
def test_discover_source_checks_ignores_the_rule_tests_when_they_are_broken(
    *, rule_test: str, source_work: Path, rule_engine: RuleEngine
) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        rule_test, encoding="utf-8"
    )

    discovered = rule_engine.discover_source_checks(root=source_work).checks

    assert list(discovered.checks) == ["sample-error"]


def test_discover_source_checks_loads_the_config_once_when_rule_tests_run(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    with patch.object(ChecksRoot, "load", wraps=ChecksRoot.load) as load:
        source = rule_engine.discover_source_checks(root=source_work)
        documents = list(source.read_rule_test_documents())
        result = source.run_rule_tests(root=source_work)

    assert [document.id for document in documents] == ["sample-error"]
    assert result == StepPassed()
    load.assert_called_once()


@pytest.mark.usefixtures("_link_rule_test_outside")
def test_read_rule_test_documents_fails_when_a_rule_test_links_outside_the_source(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work)

    with pytest.raises(ConfigError, match="rule test escapes the source"):
        list(source.read_rule_test_documents())


def test_read_rule_test_documents_reads_a_rule_test_when_it_links_to_a_sibling_folder(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    original = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    sibling = source_work / "lint" / "shared-tests" / "sample-error-test.yml"
    sibling.parent.mkdir()
    original.rename(sibling)
    try:
        original.symlink_to(sibling)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")

    source = rule_engine.discover_source_checks(root=source_work)

    assert [document.id for document in source.read_rule_test_documents()] == [
        "sample-error"
    ]


def test_read_rule_test_documents_names_the_file_when_examples_are_not_a_list(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\ninvalid: run()\n", encoding="utf-8"
    )
    source = rule_engine.discover_source_checks(root=source_work)

    with pytest.raises(ConfigError, match=r"sample-error-test\.yml: invalid:"):
        list(source.read_rule_test_documents())


def test_read_rule_test_documents_reads_nested_and_multidoc_files_when_split(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: sample-warning\nvalid:\n  - 'x = 1'\n---\n"
        "id: sample-error\ninvalid:\n"
        "  - |\n    try:\n        run()\n    except:\n        pass\n",
        encoding="utf-8",
    )

    documents = list(
        rule_engine.discover_source_checks(root=source_work).read_rule_test_documents()
    )

    assert [(doc.id, bool(doc.valid), bool(doc.invalid)) for doc in documents] == [
        ("sample-warning", True, False),
        ("sample-error", False, True),
        ("sample-error", True, False),
    ]


def test_discover_source_checks_reads_checks_when_a_rule_file_is_renamed_to_yaml(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.rename(check.with_name("different.yaml"))

    discovered = rule_engine.discover_source_checks(root=source_work).checks

    assert list(discovered.checks) == ["sample-error"]
