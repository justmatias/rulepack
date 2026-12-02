import json

import pytest


@pytest.mark.usefixtures("_write_checks_dir_config")
def test_config_command_reports_sources_when_flags_and_file_are_set(
    run_rulepack, git_repository
):
    completed = run_rulepack(
        "config",
        "--checks-dir",
        "other",
        "--json",
        working_directory=git_repository,
    )

    description = json.loads(completed.stdout)
    settings = description["settings"]
    assert completed.returncode == 0, completed.stderr
    assert "rules" not in description
    assert settings["checks_dir"] == {"value": "other", "source": "flag"}
    assert settings["scan.exclude"] == {"value": [], "source": "default"}


def test_command_exits_with_message_when_config_is_invalid(
    run_rulepack, write_config, git_repository
):
    write_config('checks_dir = ["not", "a", "path"]\n')

    completed = run_rulepack("config", working_directory=git_repository)

    assert completed.returncode == 2
    assert ".rulepack.toml" in completed.stderr


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_command_shows_a_path_source_relative_to_the_repo_when_inside_it(
    run_rulepack, git_repository
):

    completed = run_rulepack("config", "--json", working_directory=git_repository)

    assert json.loads(completed.stdout)["settings"]["sources"] == {
        "value": {"team": {"path": "packs/team"}},
        "source": "file",
    }


def test_config_reports_a_rule_as_inactive_when_ast_grep_ignores_its_file(
    run_rulepack, git_repository
):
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
    run_rulepack, git_repository
):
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
