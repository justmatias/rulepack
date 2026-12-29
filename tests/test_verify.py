from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack import sgconfig
from rulepack.config import resolve_config
from rulepack.core.errors import LintError
from rulepack.core.models.lint import StepPassed
from rulepack.packs.catalog import discovery
from rulepack.verify import check_source_packs, run_local_rule_tests


@pytest.mark.usefixtures("_stub_silent_rule_test_crash")
def test_run_local_rule_tests_reports_the_exit_code_when_ast_grep_writes_nothing(
    source_work: Path,
) -> None:
    config = resolve_config(start=source_work)

    with pytest.raises(LintError, match=r"^ast-grep test exited with code 3221225781$"):
        run_local_rule_tests(config)


@pytest.mark.usefixtures("_nest_rule_test_folders")
def test_source_lint_reads_a_rule_test_once_when_two_test_folders_reach_it(
    source_work: Path,
) -> None:
    nested = source_work / "lint" / "rule-tests" / "nested" / "sample-error-test.yml"

    with patch.object(
        discovery, "read_rule_test_documents", wraps=sgconfig.read_rule_test_documents
    ) as read:
        result = check_source_packs(source_work)

    assert result == StepPassed()
    assert [call.args[0] for call in read.call_args_list].count(nested.resolve()) == 1
