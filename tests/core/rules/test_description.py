import logging
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import FakeLoadedChecks, FakeRuleEngine
from rulepack.core.errors import ConfigError, OperationalError, ToolNotFoundError
from rulepack.core.models.config import (
    PackOverrides,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.lint import EngineError, InspectionOutcome
from rulepack.core.models.rules import PackCheck, RuleDocument
from rulepack.core.ports import PhaseObserver
from rulepack.core.rules import describe_rules
from tests.helpers.pure import build_rule_document


# pylint: disable-next=too-many-arguments  # fixtures plus caplog
def test_describe_rules_marks_pack_rule_replaced_when_project_rule_shares_its_id(
    *,
    project_root: Path,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
    caplog: pytest.LogCaptureFixture,
) -> None:
    local_path = project_root / "lint" / "rules" / "local.yml"
    config = make_team_config()
    engine, _ = build_rule_engine(
        documents=((local_path, build_rule_document("sample-error")),),
        local_severities={"sample-error": "error"},
        scanner_severities={"sample-error": "error"},
    )

    with caplog.at_level(logging.INFO):
        rules = describe_rules(
            config=config,
            checks=pack_checks("sample-error"),
            engine=engine,
            observe_phase=observe_phase,
        )

    assert [(rule.id, rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("sample-error", "lint/rules/local.yml", "error", None),
        ("sample-error", "team/core", None, "replaced by a project rule"),
    ]
    assert "replaces the pack check" not in caplog.text


def test_describe_rules_keeps_native_origin_when_rule_is_outside_repository(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    outside_rule = project_root.parent / "shared-rules" / "shared.yml"
    engine, _ = build_rule_engine(
        documents=((outside_rule, build_rule_document("shared-rule")),),
        local_severities={"shared-rule": "error"},
        scanner_severities={"shared-rule": "error"},
    )

    rules = describe_rules(
        config=make_config(),
        checks={},
        engine=engine,
        observe_phase=observe_phase,
    )

    assert str(outside_rule) in [rule.origin for rule in rules]


def test_describe_rules_reports_a_rule_inactive_when_the_scanner_lacks_it(
    *,
    make_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    engine, _ = build_rule_engine(scanner_severities={"loaded": "info"})

    rules = describe_rules(
        config=make_config(),
        checks=pack_checks("loaded", "skipped"),
        engine=engine,
        observe_phase=observe_phase,
    )

    assert [(rule.id, rule.severity, rule.reason) for rule in rules] == [
        ("loaded", "info", None),
        ("skipped", None, "skipped during ast-grep rule discovery"),
    ]


def test_describe_rules_reports_a_rule_inactive_when_its_severity_is_off(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    doc = RuleDocument(id="sample", body={"id": "sample", "severity": "off"})
    engine, _ = build_rule_engine(
        documents=((project_root / "lint" / "rules" / "sample.yml", doc),),
    )

    [rule] = describe_rules(
        config=make_config(),
        checks={},
        engine=engine,
        observe_phase=observe_phase,
    )

    assert (rule.origin, rule.severity, rule.reason) == (
        "lint/rules/sample.yml",
        None,
        "disabled by severity: off",
    )


def test_describe_rules_reports_an_ambiguous_origin_when_an_ignored_rule_shares_an_id(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    rules_dir = project_root / "lint" / "rules"
    doc = build_rule_document("sample")
    engine, _ = build_rule_engine(
        documents=((rules_dir / "active.yml", doc), (rules_dir / "ignored.yml", doc)),
        scanner_severities={"sample": "hint"},
    )

    rules = describe_rules(
        config=make_config(),
        checks={},
        engine=engine,
        observe_phase=observe_phase,
    )

    assert [(rule.origin, rule.reason) for rule in rules] == [
        ("lint/rules/active.yml", "ambiguous origin for the active hint rule"),
        ("lint/rules/ignored.yml", "ambiguous origin for the active hint rule"),
    ]


def test_describe_rules_fails_when_ast_grep_rejects_a_rule(
    *,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    engine, _ = build_rule_engine(
        scanner_severities=EngineError(messages=["sample.yml: invalid rule"])
    )

    with pytest.raises(ConfigError, match=r"sample\.yml"):
        describe_rules(
            config=make_config(),
            checks={},
            engine=engine,
            observe_phase=observe_phase,
        )


def test_describe_rules_reports_a_pack_rule_inactive_when_it_is_disabled(
    *,
    make_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    engine, _ = build_rule_engine(scanner_severities={"sample-error": "error"})
    checks = pack_checks("sample-error")

    enabled = describe_rules(
        config=make_config(),
        checks=checks,
        engine=engine,
        observe_phase=observe_phase,
    )
    disabled = describe_rules(
        config=make_config(
            values=ProjectConfig(pack_overrides=PackOverrides(disable=["sample-error"]))
        ),
        checks=checks,
        engine=engine,
        observe_phase=observe_phase,
    )

    assert [rule.reason for rule in enabled] == [None]
    assert [rule.reason for rule in disabled] == ["disabled by pack_overrides.disable"]


def test_describe_rules_reports_the_pack_rule_active_when_the_project_rule_is_ignored(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    local_path = project_root / "lint" / "rules" / "local.yml"
    engine, _ = build_rule_engine(
        documents=((local_path, build_rule_document("sample-error")),),
        local_severities={},
        scanner_severities={"sample-error": "error"},
    )

    rules = describe_rules(
        config=make_config(),
        checks=pack_checks("sample-error"),
        engine=engine,
        observe_phase=observe_phase,
    )

    assert [(rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("team/core", "error", None),
        ("lint/rules/local.yml", None, "skipped during ast-grep rule discovery"),
    ]


@pytest.mark.parametrize(
    ("inspection_failure", "pattern"),
    [
        pytest.param(
            EngineError(messages=["broken.yml: missing rule"]),
            "broken.yml",
            id="broken-rule",
        ),
        pytest.param(
            ToolNotFoundError("'ast-grep' was not found"),
            "'ast-grep' was not found",
            id="missing-ast-grep",
        ),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_describe_rules_fails_on_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    project_root: Path,
    make_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
    inspection_failure: InspectionOutcome | Exception,
    pattern: str,
) -> None:
    local_path = project_root / "lint" / "rules" / "local.yml"
    engine, _ = build_rule_engine(
        documents=((local_path, build_rule_document("sample-error")),),
        local_severities=inspection_failure,
        scanner_severities=inspection_failure,
    )

    with pytest.raises(OperationalError, match=pattern):
        describe_rules(
            config=make_config(),
            checks=pack_checks("sample-error"),
            engine=engine,
            observe_phase=observe_phase,
        )


def test_describe_rules_returns_empty_when_the_project_has_no_scanner(
    *,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    engine, _ = build_rule_engine(has_scanner=False)

    assert (
        describe_rules(
            config=make_config(),
            checks={},
            engine=engine,
            observe_phase=observe_phase,
        )
        == []
    )
