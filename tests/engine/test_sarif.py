import pytest
from pydantic import ValidationError

from rulepack.engine.sarif import SarifLog


def test_sarif_log_rejects_document_when_it_is_not_a_complete_report(
    incomplete_sarif_document: str,
) -> None:
    with pytest.raises(ValidationError):
        SarifLog.model_validate_json(incomplete_sarif_document)
