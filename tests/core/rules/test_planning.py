from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import FakeLoadedChecks, FakeRuleEngine
from rulepack.core.models.config import PackOverrides, ResolvedConfig
from rulepack.core.models.rules import PackCheck
from rulepack.core.ports import PhaseObserver
from rulepack.core.rules import open_lint_scanner
from tests.helpers.pure import build_rule_document


def test_open_scanner_sorts_pack_bodies_by_check_id_when_two_checks_are_selected(
    *,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config(packs=["team/python-core"])
    engine, project = build_rule_engine()

    with open_lint_scanner(
        config=config,
        checks=pack_checks(
            "sample-warning",
            "sample-error",
            pack="team/python-core",
            bodies={
                "sample-warning": {"severity": "warning"},
                "sample-error": {"severity": "error"},
            },
        ),
        user_rules=None,
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert [(body["id"], body["severity"]) for body in call.pack_bodies] == [
        ("sample-error", "error"),
        ("sample-warning", "warning"),
    ]


def test_open_scanner_applies_a_severity_override_when_pack_overrides_set_one(
    *,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config(
        packs=["team/python-core"],
        pack_overrides=PackOverrides(severity={"sample-error": "info"}),
    )
    engine, project = build_rule_engine()

    with open_lint_scanner(
        config=config,
        checks=pack_checks(
            "sample-error",
            pack="team/python-core",
            bodies={"sample-error": {"severity": "error"}},
        ),
        user_rules=None,
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert call.pack_bodies == [{"id": "sample-error", "severity": "info"}]


@pytest.mark.parametrize(
    ("overrides", "body"),
    [
        pytest.param(PackOverrides(disable=["sample-error"]), {}, id="disabled"),
        pytest.param(PackOverrides(), {"severity": "off"}, id="severity-off"),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_open_scanner_passes_empty_pack_bodies_when_no_pack_check_can_run(
    *,
    overrides: PackOverrides,
    body: dict[object, object],
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config(pack_overrides=overrides)
    engine, project = build_rule_engine()

    with open_lint_scanner(
        config=config,
        checks=pack_checks("sample-error", bodies={"sample-error": body}),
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


def test_open_scanner_runs_the_pack_check_when_a_user_rule_shares_its_id(
    *,
    fake_home: Path,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config()
    engine, project = build_rule_engine(
        user_checks=[
            [build_rule_document("personal-error")],
            [build_rule_document("sample-error")],
        ]
    )

    with open_lint_scanner(
        config=config,
        checks=pack_checks("sample-error"),
        user_rules=fake_home / ".config" / "rulepack" / "lint" / "rules",
        engine=engine,
        observe_phase=observe_phase,
    ):
        pass

    [call] = project.opened_calls
    assert [body["id"] for body in call.pack_bodies] == ["sample-error"]
    assert [[body["id"] for body in group] for group in call.user_groups] == [
        ["personal-error"]
    ]


def test_open_scanner_runs_the_pack_check_only_when_colliding_local_check_is_ignored(
    *,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_local_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    config = make_team_config()
    ignored_engine, ignored_project = build_local_rule_engine(local_severities={})
    loaded_engine, loaded_project = build_local_rule_engine(
        local_severities={"sample-error": "error"},
    )

    with open_lint_scanner(
        config=config,
        checks=pack_checks("sample-error"),
        user_rules=None,
        engine=ignored_engine,
        observe_phase=observe_phase,
    ):
        pass
    with open_lint_scanner(
        config=config,
        checks=pack_checks("sample-error"),
        user_rules=None,
        engine=loaded_engine,
        observe_phase=observe_phase,
    ):
        pass

    assert [body["id"] for body in ignored_project.opened_calls[0].pack_bodies] == [
        "sample-error"
    ]
    assert loaded_project.opened_calls[0].pack_bodies == []


def test_open_scanner_runs_the_personal_rule_only_when_colliding_local_check_is_ignored(
    *,
    fake_home: Path,
    make_config: Callable[..., ResolvedConfig],
    build_local_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    user_rules = fake_home / ".config" / "rulepack" / "lint" / "rules"
    ignored_engine, ignored_project = build_local_rule_engine(
        check_id="personal-error",
        local_severities={},
        user_checks=[[build_rule_document("personal-error")]],
    )
    loaded_engine, loaded_project = build_local_rule_engine(
        check_id="personal-error",
        local_severities={"personal-error": "error"},
        user_checks=[[build_rule_document("personal-error")]],
    )

    with open_lint_scanner(
        config=make_config(),
        checks={},
        user_rules=user_rules,
        engine=ignored_engine,
        observe_phase=observe_phase,
    ):
        pass
    with open_lint_scanner(
        config=make_config(),
        checks={},
        user_rules=user_rules,
        engine=loaded_engine,
        observe_phase=observe_phase,
    ):
        pass

    assert [
        [body["id"] for body in group]
        for group in ignored_project.opened_calls[0].user_groups
    ] == [["personal-error"]]
    assert loaded_project.opened_calls[0].user_groups == []
