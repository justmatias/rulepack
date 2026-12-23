import json
import logging
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from rulepack.config import resolve_config
from rulepack.rules import describe_rules


def test_config_reports_locked_severity_when_a_pack_rule_is_overridden(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    locked_consumer: Path,
    append_config: Callable[[str], None],
    lock_text: str,
    scan: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    append_config('\n[pack_overrides]\nseverity = { sample-error = "warning" }\n')

    completed = run_rulepack(
        "config", "--rules", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    commit = tomllib.loads(lock_text)["sources"]["team"]["commit"]
    assert json.loads(completed.stdout)["rules"] == [
        {
            "id": "sample-error",
            "origin": "team/python-core",
            "commit": commit,
            "severity": "warning",
            "reason": None,
        }
    ]
    _, report = scan(locked_consumer)
    assert [finding["severity"] for finding in report["scan"]["findings"]] == [
        "warning"
    ]


def test_config_explains_why_a_pack_rule_is_inactive_when_disabled(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    locked_consumer: Path,
    append_config: Callable[[str], None],
) -> None:
    append_config('\n[pack_overrides]\ndisable = ["sample-error"]\n')

    completed = run_rulepack("config", "--rules", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert "disabled by pack_overrides.disable" in completed.stdout


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_config_reports_both_origins_when_a_project_rule_replaces_a_pack_rule(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], locked_consumer: Path
) -> None:
    completed = run_rulepack(
        "config", "--rules", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    project_rule, pack_rule = json.loads(completed.stdout)["rules"]
    assert project_rule == {
        "id": "sample-error",
        "origin": "lint/rules/local.yml",
        "commit": None,
        "severity": "error",
        "reason": None,
    }
    assert pack_rule["id"] == project_rule["id"]
    assert pack_rule["origin"] == "team/python-core"
    assert pack_rule["severity"] is None
    assert pack_rule["reason"] == "replaced by a project rule"


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_config_reports_the_pack_rule_active_when_the_project_rule_is_ignored(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], locked_consumer: Path
) -> None:
    completed = run_rulepack(
        "config", "--rules", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    pack_rule, project_rule = json.loads(completed.stdout)["rules"]
    assert (pack_rule["origin"], pack_rule["severity"], pack_rule["reason"]) == (
        "team/python-core",
        "error",
        None,
    )
    assert (project_rule["origin"], project_rule["reason"]) == (
        "lint/rules/local.yml",
        "skipped during ast-grep rule discovery",
    )


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_config_resolves_pack_selection_once_when_project_replaces_pack_rule(
    locked_consumer: Path, caplog: pytest.LogCaptureFixture
) -> None:
    local_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()
    lock_file = (locked_consumer / "rulepack.lock").resolve()

    with (
        caplog.at_level(logging.INFO),
        patch.object(
            Path, "read_text", autospec=True, side_effect=Path.read_text
        ) as read,
    ):
        rules = describe_rules(resolve_config(start=locked_consumer))

    assert [(rule.id, rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("sample-error", "lint/rules/local.yml", "error", None),
        ("sample-error", "team/python-core", None, "replaced by a project rule"),
    ]
    read_paths = [Path(call.args[0]).resolve() for call in read.call_args_list]
    assert read_paths.count(local_rule) == 1
    assert read_paths.count(lock_file) == 1
    replacement_logs = [
        record.getMessage()
        for record in caplog.records
        if "replaces the pack check" in record.getMessage()
    ]
    assert replacement_logs == [
        "lint: the repo's check sample-error replaces the pack check"
    ]


@pytest.mark.usefixtures("_write_local_check_outside_repository")
def test_describe_rules_keeps_native_origin_when_rule_is_outside_repository(
    locked_consumer: Path, outside_rule: Path
) -> None:
    rules = describe_rules(resolve_config(start=locked_consumer))

    assert str(outside_rule) in [rule.origin for rule in rules]
