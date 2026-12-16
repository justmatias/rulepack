import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.cli import config as config_cli
from rulepack.cli import dispatcher
from rulepack.config import ConfigError


@pytest.mark.usefixtures("_write_checks_dir_config")
def test_config_command_reports_sources_when_flags_and_file_are_set(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    subfolder = git_repository / "package"
    subfolder.mkdir()
    completed = run_rulepack(
        "config",
        "--checks-dir",
        "other",
        "--json",
        working_directory=subfolder,
    )

    description = json.loads(completed.stdout)
    settings = description["settings"]
    assert completed.returncode == 0, completed.stderr
    assert "rules" not in description
    assert settings["checks_dir"] == {"value": "package/other", "source": "flag"}
    assert settings["scan.exclude"] == {"value": [], "source": "default"}


def test_command_exits_with_message_when_config_is_invalid(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    write_config: Callable[..., Path],
    git_repository: Path,
) -> None:
    write_config('checks_dir = ["not", "a", "path"]\n')

    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 2
    assert ".rulepack.toml" in completed.stderr


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_command_shows_a_path_source_relative_to_the_repo_when_inside_it(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert json.loads(completed.stdout)["settings"]["sources"] == {
        "value": {"team": {"path": "packs/team"}},
        "source": "file",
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


@pytest.mark.usefixtures("_write_checks_dir_config")
def test_config_prints_each_value_with_its_source_when_json_is_not_set(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert 'checks_dir = "checks"  # file' in completed.stdout.splitlines()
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


@pytest.mark.usefixtures("_patch_tool_directories", "_change_to_git_repository")
def test_config_fails_when_ast_grep_is_not_installed(
    write_rule: Callable[..., None],
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n")

    with pytest.raises(ConfigError, match="'ast-grep' was not found"):
        config_cli.main(["--rules"])


def test_config_command_shows_packs_as_source_slash_pack_when_packs_are_selected(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    write_config: Callable[..., Path],
    git_repository: Path,
) -> None:
    write_config('packs = ["team/python-core"]\n')

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["settings"]["packs"] == {
        "value": ["team/python-core"],
        "source": "file",
    }


@pytest.mark.usefixtures("_stub_unrecognized_inspect_output")
def test_config_fails_when_ast_grep_rule_inspection_output_is_unrecognized(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_rule: Callable[..., None],
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n")

    completed = run_rulepack("config", "--rules", working_directory=git_repository)

    assert completed.returncode == 2
    assert "unrecognized ast-grep --inspect output" in completed.stderr


@pytest.mark.usefixtures("_change_to_git_repository")
def test_config_exits_two_when_ast_grep_fails_to_launch_for_rules(
    *,
    write_rule: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_rule("id: sample\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n")

    def fail_launch(*_args: object, **_kwargs: object) -> None:
        raise OSError("permission denied")

    monkeypatch.setattr(subprocess, "run", fail_launch)

    for argv in (["config", "--rules"], ["config", "--rules", "--json"]):
        caplog.clear()
        exit_code = dispatcher.main(argv)
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.out == ""
        assert "failed to run" in caplog.text
        assert "permission denied" in caplog.text
        assert "Traceback" not in caplog.text


@pytest.mark.usefixtures("_patch_tool_directories", "_change_to_git_repository")
def test_config_succeeds_when_plain_config_runs_without_ast_grep(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = dispatcher.main(["config"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "# root:" in captured.out
