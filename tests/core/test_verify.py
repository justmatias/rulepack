from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine import ChecksRoot
from rulepack.adapters.engine.fake import FakeLoadedSourceChecks, FakeRuleEngine
from rulepack.adapters.storage.fake import FakeSourceCatalogStore
from rulepack.core.errors import ConfigError, LintError, ToolNotFoundError
from rulepack.core.models.lint import StepFailedError, StepPassed
from rulepack.core.models.packs import SourceCatalog
from rulepack.core.models.rules import RuleTestDocument
from rulepack.core.ports import RuleEngine, SourceCatalogStore
from rulepack.core.verify import check_source_packs, run_local_rule_tests
from tests.helpers.integration import PROJECT_STORE


@pytest.mark.usefixtures("_stub_silent_rule_test_crash")
def test_run_local_rule_tests_reports_the_exit_code_when_ast_grep_writes_nothing(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    config = PROJECT_STORE.resolve_config(start=source_work)

    with pytest.raises(LintError, match=r"^ast-grep test exited with code 3221225781$"):
        run_local_rule_tests(config=config, engine=rule_engine)


def test_source_checks_load_the_config_once_when_rule_tests_run(
    *, source_work: Path, catalog_store: SourceCatalogStore, rule_engine: RuleEngine
) -> None:
    with patch.object(ChecksRoot, "load", wraps=ChecksRoot.load) as load:
        result = check_source_packs(
            root=source_work, catalogs=catalog_store, engine=rule_engine
        )

    assert result == StepPassed()
    load.assert_called_once()


def test_source_checks_need_both_examples_when_the_tests_cover_one_side(
    *,
    listed_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    source = replace(
        fake_source,
        discovered=listed_catalog.discovered,
        rule_tests=[RuleTestDocument(id="sample-error", invalid=["bad"])],
    )

    result = check_source_packs(
        root=listed_catalog.root,
        catalogs=FakeSourceCatalogStore(listed_catalog),
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(
        messages=["check 'sample-error' has no valid example in the rule tests"]
    )


def test_source_checks_pass_when_the_source_is_a_filesystem_root(
    *,
    listed_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    catalog = listed_catalog.model_copy(
        update={"root": Path(listed_catalog.root.anchor)}
    )
    source = replace(
        fake_source,
        discovered=catalog.discovered,
        rule_tests=[RuleTestDocument(id="sample-error", valid=["ok"], invalid=["bad"])],
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=FakeSourceCatalogStore(catalog),
        engine=replace(fake_engine, source=source),
    )

    assert result == StepPassed()


@pytest.mark.usefixtures("_keep_source_valid")
def test_source_checks_pass_when_the_source_is_valid(
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    assert verify_source() == StepPassed()


def test_source_checks_name_the_fault_when_the_source_is_broken(
    *,
    source_fault: str,
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    result = verify_source()

    assert isinstance(result, StepFailedError)
    assert source_fault in result.messages[0]


@pytest.mark.usefixtures("_link_rule_test_outside")
def test_source_checks_fail_when_a_rule_test_links_outside_the_source(
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    with pytest.raises(ConfigError, match="rule test escapes the source"):
        verify_source()


@pytest.mark.usefixtures("_export_check_without_tests")
def test_source_checks_name_both_sides_when_a_check_has_no_tests(
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    assert verify_source() == StepFailedError(
        messages=[
            "check 'sample-warning' has no valid example in the rule tests",
            "check 'sample-warning' has no invalid example in the rule tests",
        ]
    )


@pytest.mark.usefixtures("_remove_invalid_examples")
def test_source_checks_name_the_side_when_one_side_is_missing(
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    assert verify_source() == StepFailedError(
        messages=["check 'sample-error' has no invalid example in the rule tests"]
    )


def test_source_checks_pass_when_a_rule_test_links_to_a_sibling_folder(
    *,
    source_work: Path,
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    original = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    sibling = source_work / "lint" / "shared-tests" / "sample-error-test.yml"
    sibling.parent.mkdir()
    original.rename(sibling)
    try:
        original.symlink_to(sibling)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")

    assert verify_source() == StepPassed()


def test_source_checks_fail_when_a_configured_test_folder_is_missing(
    *,
    source_work: Path,
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n"
        "testConfigs:\n  - testDir: rule-tests\n  - testDir: missing-tests\n",
        encoding="utf-8",
    )

    with pytest.raises(LintError, match="missing-tests"):
        verify_source()


@pytest.mark.usefixtures("_hide_ast_grep")
def test_source_checks_fail_when_ast_grep_is_missing(
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    with pytest.raises(ToolNotFoundError, match="'ast-grep' was not found"):
        verify_source()


def test_source_checks_name_the_file_when_rule_test_examples_are_not_a_list(
    *,
    source_work: Path,
    verify_source: Callable[[], StepPassed | StepFailedError],
) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\ninvalid: run()\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError, match=r"sample-error-test\.yml: invalid:"):
        verify_source()


def test_source_checks_pass_when_the_manifest_has_only_empty_packs_and_no_tests(
    *, tmp_path: Path, catalog_store: SourceCatalogStore, rule_engine: RuleEngine
) -> None:
    (tmp_path / "packs.toml").write_text(
        "[packs.empty]\nchecks = []\n", encoding="utf-8"
    )

    result = check_source_packs(
        root=tmp_path, catalogs=catalog_store, engine=rule_engine
    )

    assert result == StepPassed()
