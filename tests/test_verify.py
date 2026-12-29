from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine import ChecksRoot, read_rule_test_documents
from rulepack.adapters.engine.fake import FakeLoadedSourceChecks, FakeRuleEngine
from rulepack.config import resolve_config
from rulepack.core.errors import LintError
from rulepack.core.models.lint import StepFailedError, StepPassed
from rulepack.core.models.packs import SourceChecks
from rulepack.core.models.rules import RuleTestDocument
from rulepack.core.ports import RuleEngine
from rulepack.verify import check_source_packs, run_local_rule_tests


@pytest.mark.usefixtures("_stub_silent_rule_test_crash")
def test_run_local_rule_tests_reports_the_exit_code_when_ast_grep_writes_nothing(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    config = resolve_config(start=source_work)

    with pytest.raises(LintError, match=r"^ast-grep test exited with code 3221225781$"):
        run_local_rule_tests(config, engine=rule_engine)


@pytest.mark.usefixtures("_nest_rule_test_folders")
def test_source_lint_reads_a_rule_test_once_when_two_test_folders_reach_it(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    nested = source_work / "lint" / "rule-tests" / "nested" / "sample-error-test.yml"

    with patch(
        "rulepack.adapters.engine.ast_grep.discovery.read_rule_test_documents",
        wraps=read_rule_test_documents,
    ) as read:
        result = check_source_packs(source_work, engine=rule_engine)

    assert result == StepPassed()
    assert [call.args[0] for call in read.call_args_list].count(nested.resolve()) == 1


def test_source_checks_load_the_config_once_when_rule_tests_run(
    source_work: Path, rule_engine: RuleEngine
) -> None:
    with patch.object(ChecksRoot, "load", wraps=ChecksRoot.load) as load:
        assert check_source_packs(source_work, engine=rule_engine) == StepPassed()

    load.assert_called_once()


def test_source_checks_need_both_examples_when_the_tests_cover_one_side(
    *,
    source_work: Path,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    rule_engine: RuleEngine,
) -> None:
    checks: SourceChecks = rule_engine.discover_source_checks(root=source_work).checks
    source = replace(
        fake_source,
        discovered=checks,
        rule_tests=[RuleTestDocument(id="sample-error", invalid=["bad"])],
    )

    result = check_source_packs(source_work, engine=replace(fake_engine, source=source))

    assert result == StepFailedError(
        messages=["check 'sample-error' has no valid example in the rule tests"]
    )


def test_local_rule_tests_return_the_engine_result_when_given_the_checks_folder(
    source_work: Path, fake_engine: FakeRuleEngine
) -> None:
    config = resolve_config(start=source_work)
    engine = replace(fake_engine, local_tests={config.checks_dir: StepPassed()})

    assert run_local_rule_tests(config, engine=engine) == StepPassed()


def test_source_checks_report_the_failed_rule_tests_when_every_check_is_listed(
    *,
    source_work: Path,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    failed = StepFailedError(messages=["rule test failed"])
    engine = replace(fake_engine, source=replace(fake_source, tested=failed))
    (source_work / "packs.toml").write_text("", encoding="utf-8")

    assert check_source_packs(source_work, engine=engine) == failed
