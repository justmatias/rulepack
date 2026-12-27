import json
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.cli.helpers import unshare_local_rule_id
from tests.helpers import run_command


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_command_reports_sources_when_run_from_a_subfolder(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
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
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    write_config: Callable[..., Path],
    git_repository: Path,
) -> None:
    write_config('packs = "not-a-list"\n')

    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 2
    assert ".rulepack.toml" in completed.stderr


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_command_shows_a_path_source_relative_to_the_repo_when_inside_it(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert json.loads(completed.stdout)["settings"]["sources"] == {
        "team": {"path": "packs/team"},
    }


def test_config_reports_a_rule_as_inactive_when_ast_grep_ignores_its_file(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    rules = git_repository / "lint" / "rules"
    rules.mkdir(parents=True)
    (rules / ".ignore").write_text("ignored*.yml\n", encoding="utf-8")
    (rules / "ignored-invalid.yml").write_text("id: [unclosed\n", encoding="utf-8")
    (rules / "ignored-encoding.yml").write_bytes(b"\xff")
    (rules / "ignored.yml").write_text(
        "id: ignored\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n",
        encoding="utf-8",
    )

    completed = run_rulepack(
        "config", "--rules", "--json", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["rules"] == [
        {
            "id": "ignored",
            "origin": "lint/rules/ignored.yml",
            "commit": None,
            "severity": None,
            "reason": "skipped during ast-grep rule discovery",
        }
    ]


def test_config_reports_ambiguous_origin_when_an_ignored_rule_shares_an_active_id(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    rules = git_repository / "lint" / "rules"
    rules.mkdir(parents=True)
    (rules / ".ignore").write_text("ignored.yml\n", encoding="utf-8")
    for filename in ("active.yml", "ignored.yml"):
        (rules / filename).write_text(
            "id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n",
            encoding="utf-8",
        )

    completed = run_rulepack(
        "config", "--rules", "--json", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    entries = json.loads(completed.stdout)["rules"]
    assert [entry["origin"] for entry in entries] == [
        "lint/rules/active.yml",
        "lint/rules/ignored.yml",
    ]
    assert {entry["reason"] for entry in entries} == {
        "ambiguous origin for the active hint rule"
    }


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_prints_each_value_when_json_is_not_set(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert 'scan.exclude = ["generated/**"]' in completed.stdout.splitlines()
    assert "# Rules" not in completed.stdout


def test_config_prints_none_when_there_are_no_rules(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.endswith("# Rules\n(none)\n")


def test_config_explains_why_a_rule_is_inactive_when_its_severity_is_off(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_rule: Callable[..., None],
) -> None:
    write_rule(
        "id: sample\nlanguage: Python\nseverity: off\nmessage: Match\n"
        "rule: {pattern: pass}\n"
    )

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert "sample [lint/rules/sample.yml]  disabled by severity: off" in (
        completed.stdout
    )


def test_config_names_the_file_when_a_document_has_no_id(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_rule: Callable[..., None],
) -> None:
    write_rule("ignored.yml\n", ".ignore")
    write_rule("message: No id\n", "ignored.yml")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert (
        "ignored.yml: every rule document needs a non-empty string id"
        in completed.stderr
    )


def test_config_fails_when_ast_grep_rejects_a_rule(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_rule: Callable[..., None],
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: No rule\n")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "sample.yml" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_config_fails_when_the_sgconfig_is_not_valid_yaml(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / "lint").mkdir()
    (git_repository / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [unclosed\n", encoding="utf-8"
    )

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "while parsing a flow sequence" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_config_fails_when_the_sgconfig_is_not_a_mapping(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    (git_repository / "lint").mkdir()
    (git_repository / "lint" / "sgconfig.yml").write_text("- rules\n", encoding="utf-8")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "the ast-grep config must be a mapping" in completed.stderr


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_fails_when_ast_grep_is_not_installed(
    *,
    write_rule: Callable[..., None],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "'ast-grep' was not found" in completed.stderr


@pytest.mark.usefixtures("_patch_tool_directories")
def test_config_runs_without_ast_grep_when_rules_are_not_requested(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
) -> None:
    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert "# Rules" not in completed.stdout


def test_config_command_shows_packs_as_source_slash_pack_when_packs_are_selected(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    write_config: Callable[..., Path],
    git_repository: Path,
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


@pytest.mark.usefixtures("_cause_ast_grep_error")
def test_config_fails_on_the_ast_grep_error_when_a_local_rule_shares_its_id(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    shared_id_repository: Path,
    ast_grep_error: str,
) -> None:
    shared = run_rulepack("config", "--rules", working_directory=shared_id_repository)

    assert (shared.returncode, shared.stdout) == (2, "")
    assert ast_grep_error in shared.stderr

    unshare_local_rule_id(shared_id_repository)
    unshared = run_rulepack("config", "--rules", working_directory=shared_id_repository)

    assert (unshared.returncode, unshared.stdout, unshared.stderr) == (
        shared.returncode,
        shared.stdout,
        shared.stderr,
    )
