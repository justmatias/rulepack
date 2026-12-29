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
    *, locked_consumer: Path, outside_rule: Path, describe_project: DescribeProject
) -> None:
    rules = describe_project(locked_consumer)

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
