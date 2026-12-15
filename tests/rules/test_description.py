import json
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.rules import description, merged_sgconfig


def test_config_reports_locked_severity_when_a_pack_rule_is_overridden(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    locked_consumer: Path,
    append_config: Callable[[str], None],
    lock_text: str,
    scan: Callable[..., tuple[int, dict]],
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
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], locked_consumer: Path
) -> None:
    with (
        patch.object(
            merged_sgconfig,
            "collect_pack_checks",
            wraps=merged_sgconfig.collect_pack_checks,
        ) as collect,
        patch.object(
            merged_sgconfig,
            "resolve_pack_exclusions",
            wraps=merged_sgconfig.resolve_pack_exclusions,
        ) as exclude,
        patch.object(description, "collect_pack_checks", collect, create=True),
        patch.object(description, "resolve_pack_exclusions", exclude, create=True),
    ):
        completed = run_rulepack(
            "config", "--rules", "--json", working_directory=locked_consumer
        )

    assert completed.returncode == 0, completed.stderr
    collect.assert_called_once()
    exclude.assert_called_once()
