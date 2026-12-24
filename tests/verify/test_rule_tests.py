from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.lint import LintError
from rulepack.verify import run_local_rule_tests


@pytest.mark.usefixtures("_stub_silent_rule_test_crash")
def test_run_local_rule_tests_reports_the_exit_code_when_ast_grep_writes_nothing(
    source_work: Path,
) -> None:
    config = resolve_config(start=source_work)

    with pytest.raises(LintError, match=r"^ast-grep test exited with code 3221225781$"):
        run_local_rule_tests(config)
