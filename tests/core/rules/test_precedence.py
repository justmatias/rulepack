from collections.abc import Callable
from pathlib import Path

from rulepack.adapters.engine.fake import FakeLoadedChecks, FakeRuleEngine
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.rules import PackCheck
from rulepack.core.ports import PhaseObserver
from rulepack.core.rules import open_lint_scanner
from tests.helpers.pure import build_rule_document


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
    project_root: Path,
    make_team_config: Callable[..., ResolvedConfig],
    pack_checks: Callable[..., dict[str, PackCheck]],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    local_path = project_root / "lint" / "rules" / "local.yml"
    local_doc = build_rule_document("sample-error")
    config = make_team_config()
    ignored_engine, ignored_project = build_rule_engine(
        documents=((local_path, local_doc),),
        local_severities={},
    )
    loaded_engine, loaded_project = build_rule_engine(
        documents=((local_path, local_doc),),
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
    project_root: Path,
    fake_home: Path,
    make_config: Callable[..., ResolvedConfig],
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
    observe_phase: PhaseObserver,
) -> None:
    local_path = project_root / "lint" / "rules" / "local.yml"
    local_doc = build_rule_document("personal-error")
    user_rules = fake_home / ".config" / "rulepack" / "lint" / "rules"
    ignored_engine, ignored_project = build_rule_engine(
        documents=((local_path, local_doc),),
        local_severities={},
        user_checks=[[build_rule_document("personal-error")]],
    )
    loaded_engine, loaded_project = build_rule_engine(
        documents=((local_path, local_doc),),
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
