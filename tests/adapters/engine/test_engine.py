from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.lint import FullRootTarget, JsonScanFindings
from rulepack.core.ports import RuleEngine


@pytest.mark.usefixtures("_ignore_rule_files")
def test_project_checks_skip_unreadable_files_when_ast_grep_ignores_them(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    loaded = rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=True)

    assert [document.id for _, document in loaded.project_checks] == ["ignored"]
    assert loaded.inspect_local(root=tmp_path, enable_all=True) == {}


@pytest.mark.usefixtures("_ignore_rule_files")
def test_project_checks_fail_when_an_ignored_document_has_no_id(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    (tmp_path / "rules" / "ignored.yml").write_text(
        "message: No id\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError, match=r"ignored\.yml: every rule document needs"):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=True)


def test_project_checks_name_the_yaml_error_when_a_rule_file_is_malformed(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "broken.yml").write_text("id: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="while parsing a flow sequence"):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=False)


def test_project_checks_fail_when_the_sgconfig_cannot_load(
    *, tmp_path: Path, bad_sgconfig: str, rule_engine: RuleEngine
) -> None:
    with pytest.raises(ConfigError, match=bad_sgconfig):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=False)


def test_reading_checks_names_the_sgconfig_when_a_test_config_has_no_test_directory(
    read_sgconfig_without_test_directory: Callable[[], object],
) -> None:
    with pytest.raises(ConfigError) as error:
        read_sgconfig_without_test_directory()

    assert "sgconfig.yml: " in str(error.value)
    assert "testConfigs.0.testDir: Field required" in str(error.value)


def test_scanner_matches_the_text_when_a_rule_regex_looks_like_a_yaml_number(
    *, source_work: Path, number_like_rules: Path, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work).checks
    [user_documents] = rule_engine.read_user_checks(number_like_rules)
    loaded = rule_engine.load_project_checks(
        checks_dir=source_work / "none", skip_unreadable=False
    )

    with loaded.open_scanner(
        pack_bodies=[document.body for document in source.checks.values()],
        user_groups=[[document.body for document in user_documents]],
        needs_temporary_config=True,
    ) as scanner:
        assert scanner is not None
        result = scanner.scan_json(root=source_work, target=FullRootTarget(excludes=()))

    assert isinstance(result, JsonScanFindings)
    assert sorted(finding.rule for finding in result.findings) == [
        "personal-error",
        "sample-error",
    ]


def test_scanner_reports_the_check_id_when_it_is_a_string_scalar(
    *, source_work: Path, scalar_check_id: str, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work).checks
    loaded = rule_engine.load_project_checks(
        checks_dir=source_work / "none", skip_unreadable=False
    )

    with loaded.open_scanner(
        pack_bodies=[document.body for document in source.checks.values()],
        user_groups=[],
        needs_temporary_config=True,
    ) as scanner:
        assert scanner is not None
        result = scanner.scan_json(root=source_work, target=FullRootTarget(excludes=()))

    assert list(source.checks) == [scalar_check_id]
    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {scalar_check_id}
