from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.core.models.lint import InspectionOutcome
from rulepack.core.models.rules import RuleDocument


@pytest.fixture
def build_rule_engine(
    *,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
) -> Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]]:
    def build(
        *,
        documents: tuple[tuple[Path, RuleDocument], ...] = (),
        local_severities: InspectionOutcome | Exception | None = None,
        scanner_severities: InspectionOutcome | Exception | None = None,
        user_checks: list[list[RuleDocument]] | None = None,
        has_scanner: bool = True,
    ) -> tuple[FakeRuleEngine, FakeLoadedChecks]:
        resolved_local: InspectionOutcome | Exception = (
            {} if local_severities is None else local_severities
        )
        resolved_scanner: InspectionOutcome | Exception = (
            {} if scanner_severities is None else scanner_severities
        )
        scanner = (
            replace(fake_scanner, severities=resolved_scanner) if has_scanner else None
        )
        project = replace(
            fake_project,
            documents=documents,
            scanner=scanner,
            local_severities=resolved_local,
            opened_calls=[],
        )
        engine = replace(
            fake_engine,
            project=project,
            user_checks=user_checks or [],
        )
        return engine, project

    return build
