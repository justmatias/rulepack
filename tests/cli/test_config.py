import json
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers.integration import run_command

from .helpers import RunCommand, RunScan


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_command_reports_sources_when_run_from_a_subfolder(
    run_rulepack: RunCommand, git_repository: Path
) -> None:
    subfolder = git_repository / "package"
    subfolder.mkdir()
    completed = run_rulepack("config", "--json", working_directory=subfolder)

    description = json.loads(completed.stdout)
    settings = description["settings"]
    assert completed.returncode == 0, completed.stderr
    assert "rules" not in description
    assert settings["scan.exclude"] == ["generated/**"]


def test_command_exits_with_message_when_config_is_invalid(
    *, run_rulepack: RunCommand, write_config: Callable[..., Path], git_repository: Path
) -> None:
    write_config('packs = "not-a-list"\n')

    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 2
    assert ".rulepack.toml" in completed.stderr


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_command_shows_a_path_source_relative_to_the_repo_when_inside_it(
    run_rulepack: RunCommand, git_repository: Path
) -> None:

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert json.loads(completed.stdout)["settings"]["sources"] == {
        "team": {"path": "packs/team"},
    }


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_prints_each_value_when_json_is_not_set(
    run_rulepack: RunCommand, git_repository: Path
) -> None:
    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert 'scan.exclude = ["generated/**"]' in completed.stdout.splitlines()
    assert "# Rules" not in completed.stdout


def test_config_prints_none_when_there_are_no_rules(
    run_rulepack: RunCommand, git_repository: Path
) -> None:
    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.endswith("# Rules\n(none)\n")


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_fails_when_ast_grep_is_not_installed(
    *, write_rule: Callable[..., None], run_rulepack: RunCommand, git_repository: Path
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "'ast-grep' was not found" in completed.stderr


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_runs_without_ast_grep_when_rules_are_not_requested(
    run_rulepack: RunCommand, git_repository: Path
) -> None:
    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert "# Rules" not in completed.stdout


def test_config_command_shows_packs_as_source_slash_pack_when_packs_are_selected(
    *, run_rulepack: RunCommand, write_config: Callable[..., Path], git_repository: Path
) -> None:
    write_config('packs = ["team/python-core"]\n')

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["settings"]["packs"] == ["team/python-core"]


@pytest.mark.usefixtures("_set_cp1252_terminal_encoding", "_select_non_ascii_pack")
def test_config_escapes_a_pack_name_when_stdout_cannot_encode_it(
    path_consumer: Path,
) -> None:
    completed = run_command(
        [sys.executable, "-m", "rulepack", "config", "--rules"], path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert r"team/\u65e5\u672c" in completed.stdout


def test_config_reports_locked_severity_when_a_pack_rule_is_overridden(
    *,
    run_rulepack: RunCommand,
    locked_consumer: Path,
    append_config: Callable[[str], None],
    lock_text: str,
    scan: RunScan,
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
    text = run_rulepack("config", "--rules", working_directory=locked_consumer)
    assert text.returncode == 0, text.stderr
    assert f"sample-error [team/python-core@{commit}]  warning" in text.stdout
    _, report = scan(locked_consumer)
    assert [finding["severity"] for finding in report["scan"]["findings"]] == [
        "warning"
    ]
