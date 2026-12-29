from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.engine import AstGrepScan, EngineError, Finding, JsonScanFindings
from rulepack.lint import FindingsLintRun
from tests.conftest import FindingFactory


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture
def patch_json_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[JsonScanFindings | EngineError], None]:
    """Replace the ast-grep JSON scan with a given result."""

    def patch(result: JsonScanFindings | EngineError) -> None:
        monkeypatch.setattr(AstGrepScan, "run_json", lambda _scan: result)

    return patch


@pytest.fixture
def findings_run(lint_sandbox: Path) -> FindingsLintRun:
    """A full findings scan of the sandbox."""
    return FindingsLintRun(config=resolve_config(start=lint_sandbox))
