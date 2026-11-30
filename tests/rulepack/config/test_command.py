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

    settings = json.loads(completed.stdout)["settings"]
    assert completed.returncode == 0, completed.stderr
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
