from collections.abc import Callable
from pathlib import Path

from rulepack.adapters.engine.fake import FakeLoadedChecks, FakeRuleEngine
from rulepack.core.models.config import PackOverrides, ResolvedConfig
from rulepack.core.models.rules import PackCheck, RuleDocument
from rulepack.core.ports import PhaseObserver
from rulepack.core.rules import open_lint_scanner
from tests.helpers.pure import build_rule_document


def test_open_scanner_sorts_pack_bodies_and_applies_overrides_when_two_checks_are_selected(
    *,
    make_team_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config(
        pack="team/python-core",
        pack_overrides=PackOverrides(severity={"sample-error": "info"}),
    )
    checks = {
        "sample-warning": PackCheck(
            pack="team/python-core",
            document=RuleDocument(
                id="sample-warning",
                body={"id": "sample-warning", "severity": "warning"},
            ),
            commit=None,
        ),
        "sample-error": PackCheck(
            pack="team/python-core",
            document=RuleDocument(
                id="sample-error",
                body={"id": "sample-error", "severity": "error"},
            ),
            commit=None,
        ),
    }
    engine, project = build_rule_engine()

    with open_lint_scanner(
        engine=engine,
        config=config,
        checks=checks,
        user_rules=None,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert engine.loaded_adds_rules == [True]
    assert [(body["id"], body["severity"]) for body in call.pack_bodies] == [
        ("sample-error", "info"),
        ("sample-warning", "warning"),
    ]


def test_open_scanner_passes_empty_pack_bodies_when_all_pack_checks_are_disabled(
    *,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config(
        pack_overrides=PackOverrides(disable=["sample-error"]),
    )
    engine, project = build_rule_engine()

    with open_lint_scanner(
        config=config,
        checks=pack_checks("sample-error"),
        user_rules=None,
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert engine.loaded_adds_rules == [True]
    assert call.pack_bodies == []


def test_open_scanner_skips_temporary_config_when_nothing_is_combined(
    *,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    engine, project = build_rule_engine()

    with open_lint_scanner(
        config=make_config(),
        checks={},
        user_rules=None,
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert engine.loaded_adds_rules == [False]
    assert call.pack_bodies == []
    assert call.user_groups == []


def test_open_scanner_requests_temporary_config_when_only_user_rules_are_set(
    *,
    fake_home: Path,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    personal = build_rule_document("personal-error")
    engine, project = build_rule_engine(user_checks=[[personal]])

    with open_lint_scanner(
        config=make_config(),
        checks={},
        user_rules=fake_home / ".config" / "rulepack" / "lint" / "rules",
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert engine.loaded_adds_rules == [True]
    assert call.user_groups == [[personal.body]]
