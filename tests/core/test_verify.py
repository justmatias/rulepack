from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine import ChecksRoot
from rulepack.adapters.engine.fake import FakeLoadedSourceChecks, FakeRuleEngine
from rulepack.adapters.storage.fake import FakeSourceCatalogStore
from rulepack.core.errors import LintError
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


def test_local_rule_tests_return_the_engine_result_when_given_the_checks_folder(
    source_work: Path, fake_engine: FakeRuleEngine
) -> None:
    config = PROJECT_STORE.resolve_config(start=source_work)
    engine = replace(fake_engine, local_tests={config.checks_dir: StepPassed()})

    assert run_local_rule_tests(config=config, engine=engine) == StepPassed()


def test_source_checks_report_the_failed_rule_tests_when_every_check_is_listed(
    *,
    empty_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    failed = StepFailedError(messages=["rule test failed"])

    result = check_source_packs(
        root=empty_catalog.root,
        catalogs=FakeSourceCatalogStore(empty_catalog),
        engine=replace(fake_engine, source=replace(fake_source, tested=failed)),
    )

    assert result == failed
