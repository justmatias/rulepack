from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.core.models.lint import Finding, FindingsLintRun, JsonScanResult
from rulepack.core.ports import RuleEngine
from tests.conftest import FindingFactory
from tests.helpers import PROJECT_STORE

from .helpers import BuildJsonEngine


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture
def build_json_engine(
    *,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
) -> BuildJsonEngine:
    """A fake engine whose JSON scan has the given result."""

    def build(result: JsonScanResult) -> RuleEngine:
        scanner = replace(fake_scanner, json=result)
        return replace(fake_engine, project=replace(fake_project, scanner=scanner))

    return build


@pytest.fixture
def findings_run(lint_sandbox: Path) -> FindingsLintRun:
    """A full findings scan of the sandbox."""
    return FindingsLintRun(config=PROJECT_STORE.resolve_config(start=lint_sandbox))
