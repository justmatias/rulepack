from pathlib import Path

import pytest

from rulepack.config import resolve_config
from rulepack.engine import AstGrepScan, Finding
from rulepack.engine.outcome import JsonScanResult
from rulepack.lint import FindingsLintRun
from tests.conftest import FindingFactory

from .helpers import PatchJsonScan


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture
def patch_json_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> PatchJsonScan:
    """Replace the ast-grep JSON scan with a given result."""

    def patch(result: JsonScanResult) -> None:
        monkeypatch.setattr(AstGrepScan, "run_json", lambda _scan: result)

    return patch


@pytest.fixture
def findings_run(lint_sandbox: Path) -> FindingsLintRun:
    """A full findings scan of the sandbox."""
    return FindingsLintRun(config=resolve_config(start=lint_sandbox))
