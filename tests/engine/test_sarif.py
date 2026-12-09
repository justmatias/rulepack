import subprocess

import pytest
from pydantic import ValidationError

from rulepack.engine import INVALID_SARIF_MESSAGE, EngineError, SarifLog, parse_sarif


def test_sarif_log_rejects_document_when_it_is_not_a_complete_report(
    incomplete_sarif_document: str,
) -> None:
    with pytest.raises(ValidationError):
        SarifLog.model_validate_json(incomplete_sarif_document)


def test_sarif_scan_preserves_diagnostics_when_a_result_is_malformed(
    scan_with_malformed_sarif_result: subprocess.CompletedProcess[str],
) -> None:
    assert parse_sarif(scan_with_malformed_sarif_result) == EngineError(
        messages=["ast-grep: scan interrupted", INVALID_SARIF_MESSAGE]
    )
