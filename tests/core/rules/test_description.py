import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.runtime import measure_phase
from rulepack.core.errors import ConfigError, OperationalError
from rulepack.core.models.rules import PackCheck
from rulepack.core.rules import describe_rules
from tests.helpers.integration import PROJECT_STORE

from .helpers import DescribeProject


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_config_resolves_pack_selection_once_when_project_replaces_pack_rule(
    *,
    locked_consumer: Path,
    caplog: pytest.LogCaptureFixture,
    describe_project: DescribeProject,
) -> None:
    local_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()
    lock_file = (locked_consumer / "rulepack.lock").resolve()

    with (
        caplog.at_level(logging.INFO),
        patch.object(
            Path, "read_text", autospec=True, side_effect=Path.read_text
        ) as read,
    ):
        rules = describe_project(locked_consumer)

    assert [(rule.id, rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("sample-error", "lint/rules/local.yml", "error", None),
        ("sample-error", "team/python-core", None, "replaced by a project rule"),
    ]
    read_paths = [Path(call.args[0]).resolve() for call in read.call_args_list]
    assert read_paths.count(local_rule) == 1
    assert read_paths.count(lock_file) == 1
    assert "replaces the pack check" not in caplog.text


@pytest.mark.usefixtures("_write_local_check_outside_repository")
def test_describe_rules_keeps_native_origin_when_rule_is_outside_repository(
    *, path_consumer: Path, outside_rule: Path, describe_project: DescribeProject
) -> None:
    rules = describe_project(path_consumer)

    assert str(outside_rule) in [rule.origin for rule in rules]


def test_describe_rules_reports_a_rule_inactive_when_the_scanner_lacks_it(
    *,
    tmp_path: Path,
    pack_checks: Callable[..., dict[str, PackCheck]],
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
) -> None:
    scanner = replace(fake_scanner, severities={"loaded": "info"})
    engine = replace(fake_engine, project=replace(fake_project, scanner=scanner))

    rules = describe_rules(
        config=PROJECT_STORE.resolve_config(start=tmp_path),
        checks=pack_checks("loaded", "skipped"),
        engine=engine,
        observe_phase=measure_phase,
    )

    assert [(rule.id, rule.severity, rule.reason) for rule in rules] == [
        ("loaded", "info", None),
        ("skipped", None, "skipped during ast-grep rule discovery"),
    ]


def test_describe_rules_reports_a_rule_inactive_when_its_severity_is_off(
    *,
    git_repository: Path,
    write_rule: Callable[..., None],
    describe_project: DescribeProject,
) -> None:
    write_rule(
        "id: sample\nlanguage: Python\nseverity: off\nmessage: Match\n"
        "rule: {pattern: pass}\n"
    )

    [rule] = describe_project(git_repository)

    assert (rule.origin, rule.severity, rule.reason) == (
        "lint/rules/sample.yml",
        None,
        "disabled by severity: off",
    )


def test_describe_rules_reports_an_ambiguous_origin_when_an_ignored_rule_shares_an_id(
    *,
    git_repository: Path,
    write_rule: Callable[..., None],
    describe_project: DescribeProject,
) -> None:
    write_rule("ignored.yml\n", ".ignore")
    for name in ("active.yml", "ignored.yml"):
        write_rule(
            "id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n",
            name,
        )

    rules = describe_project(git_repository)

    assert [(rule.origin, rule.reason) for rule in rules] == [
        ("lint/rules/active.yml", "ambiguous origin for the active hint rule"),
        ("lint/rules/ignored.yml", "ambiguous origin for the active hint rule"),
    ]


def test_describe_rules_fails_when_ast_grep_rejects_a_rule(
    *,
    git_repository: Path,
    write_rule: Callable[..., None],
    describe_project: DescribeProject,
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: No rule\n")

    with pytest.raises(ConfigError, match=r"sample\.yml"):
        describe_project(git_repository)


def test_describe_rules_reports_a_pack_rule_inactive_when_it_is_disabled(
    *,
    path_consumer: Path,
    describe_project: DescribeProject,
) -> None:
    assert [rule.reason for rule in describe_project(path_consumer)] == [None]

    with (path_consumer / ".rulepack.toml").open("a", encoding="utf-8") as config:
        config.write('\n[pack_overrides]\ndisable = ["sample-error"]\n')

    assert [rule.reason for rule in describe_project(path_consumer)] == [
        "disabled by pack_overrides.disable"
    ]


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_describe_rules_reports_the_pack_rule_active_when_the_project_rule_is_ignored(
    *, path_consumer: Path, describe_project: DescribeProject
) -> None:
    rules = describe_project(path_consumer)

    assert [(rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("team/python-core", "error", None),
        ("lint/rules/local.yml", None, "skipped during ast-grep rule discovery"),
    ]


@pytest.mark.usefixtures("_cause_ast_grep_error")
def test_describe_rules_fails_on_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    repository_with_shared_id: Path,
    ast_grep_error: str,
    describe_project: DescribeProject,
) -> None:
    with pytest.raises(OperationalError, match=ast_grep_error):
        describe_project(repository_with_shared_id)
