import json
import tomllib

import pytest
from syrupy.assertion import SnapshotAssertion

from .helpers import CliProject, RunCommand


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_command_reports_sources_when_run_from_a_subfolder(
    git_project: CliProject, run_rulepack: RunCommand
) -> None:
    subfolder = git_project.root / "package"
    subfolder.mkdir()
    completed = run_rulepack("config", "--json", working_directory=subfolder)

    description = json.loads(completed.stdout)
    settings = description["settings"]
    assert completed.returncode == 0, completed.stderr
    assert "rules" not in description
    assert settings["scan.exclude"] == ["generated/**"]


def test_command_exits_with_message_when_config_is_invalid(
    git_project: CliProject,
) -> None:
    git_project.write_text(".rulepack.toml", 'packs = "not-a-list"\n')

    completed = git_project.run("config")

    assert completed.returncode == 2
    assert ".rulepack.toml" in completed.stderr


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_command_shows_a_path_source_relative_to_the_repo_when_inside_it(
    git_project: CliProject,
) -> None:
    exit_code, description = git_project.run_json("config", "--json")

    assert exit_code == 0
    assert description["settings"]["sources"] == {"team": {"path": "packs/team"}}


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_prints_each_value_when_json_is_not_set(
    git_project: CliProject, cli_snapshot: SnapshotAssertion
) -> None:
    completed = git_project.run("config")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == cli_snapshot


def test_config_prints_none_when_there_are_no_rules(
    git_project: CliProject, cli_snapshot: SnapshotAssertion
) -> None:
    completed = git_project.run("config", "--rules")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == cli_snapshot


def test_config_prints_active_and_inactive_rules_when_rules_are_requested(
    path_project: CliProject, cli_snapshot: SnapshotAssertion
) -> None:
    path_project.write_rule(
        "id: sample-error\nlanguage: Python\nseverity: warning\n"
        "message: Local\nrule: {pattern: pass}\n",
        "local.yml",
    )

    completed = path_project.run("config", "--rules")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == cli_snapshot


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_fails_when_ast_grep_is_not_installed(
    git_project: CliProject,
) -> None:
    git_project.write_rule(
        "id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n"
    )

    completed = git_project.run("config", "--rules")

    assert completed.returncode == 2
    assert "'ast-grep' was not found" in completed.stderr


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_runs_without_ast_grep_when_rules_are_not_requested(
    git_project: CliProject,
) -> None:
    completed = git_project.run("config")

    assert completed.returncode == 0, completed.stderr
    assert "# Rules" not in completed.stdout


def test_config_command_shows_packs_as_source_slash_pack_when_packs_are_selected(
    git_project: CliProject,
) -> None:
    git_project.write_text(".rulepack.toml", 'packs = ["team/python-core"]\n')

    exit_code, description = git_project.run_json("config", "--json")

    assert exit_code == 0
    assert description["settings"]["packs"] == ["team/python-core"]


@pytest.mark.usefixtures("_select_non_ascii_pack")
def test_config_escapes_a_pack_name_when_stdout_cannot_encode_it(
    path_project: CliProject,
) -> None:
    completed = path_project.run("config", "--rules", stdout_encoding="cp1252")

    assert completed.returncode == 0, completed.stderr
    assert r"team/\u65e5\u672c" in completed.stdout


def test_config_reports_locked_severity_when_a_pack_rule_is_overridden(
    locked_project: CliProject,
) -> None:
    locked_project.append_text(
        ".rulepack.toml",
        '\n[pack_overrides]\nseverity = { sample-error = "warning" }\n',
    )

    exit_code, description = locked_project.run_json("config", "--rules", "--json")

    assert exit_code == 0
    commit = tomllib.loads(locked_project.read_text("rulepack.lock"))["sources"][
        "team"
    ]["commit"]
    assert description["rules"] == [
        {
            "id": "sample-error",
            "origin": "team/python-core",
            "commit": commit,
            "severity": "warning",
            "reason": None,
        }
    ]
    text = locked_project.run("config", "--rules")
    assert text.returncode == 0, text.stderr
    assert text.stdout.splitlines()[-2:] == [
        "# Rules",
        f"sample-error [team/python-core@{commit}]  warning",
    ]
    _, report = locked_project.lint()
    assert [finding["severity"] for finding in report["scan"]["findings"]] == [
        "warning"
    ]
