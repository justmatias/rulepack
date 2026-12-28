from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack import sgconfig
from rulepack.packs.catalog import building
from rulepack.verify import check_source_packs


@pytest.mark.usefixtures("_nest_rule_test_folders")
def test_source_lint_reads_a_rule_test_once_when_two_test_folders_reach_it(
    source_work: Path,
) -> None:
    nested = source_work / "lint" / "rule-tests" / "nested" / "sample-error-test.yml"

    with patch.object(
        building, "read_rule_test_documents", wraps=sgconfig.read_rule_test_documents
    ) as read:
        result = check_source_packs(source_work)

    assert result.messages == []
    assert [call.args[0] for call in read.call_args_list].count(nested.resolve()) == 1
