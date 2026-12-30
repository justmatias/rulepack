import sys
from pathlib import Path

import pytest

from rulepack.adapters.cli import main
from tests.helpers.integration import run_command

from .helpers import CliProject, assert_operational_error

parametrize_inspection_commands = pytest.mark.parametrize(
    "inspection_arguments",
    [
        ("lint", "--json"),
        ("config", "--rules"),
        ("config", "--rules", "--json"),
    ],
    ids=["lint-json", "config-rules-text", "config-rules-json"],
)


@parametrize_inspection_commands
@pytest.mark.usefixtures("_make_ast_grep_unlaunchable")
def test_inspection_identifies_tool_when_launch_fails(
    inspection_arguments: tuple[str, ...], lint_project: CliProject
) -> None:
    result = lint_project.run(*inspection_arguments)

    assert_operational_error(result, "failed to run ")
    assert "unlaunchable-ast-grep" in result.stderr


@parametrize_inspection_commands
@pytest.mark.usefixtures("_set_instant_ast_grep_timeout")
def test_inspection_reports_the_timeout_when_ast_grep_outlives_it(
    inspection_arguments: tuple[str, ...], lint_project: CliProject
) -> None:
    result = lint_project.run(*inspection_arguments)

    assert_operational_error(result, "ast-grep scan timed out after 1e-06s")


@pytest.mark.usefixtures("_hide_git")
def test_lint_identifies_git_when_changed_files_cannot_be_listed(
    lint_project: CliProject,
) -> None:
    result = lint_project.run("lint", "--changed", "--json")

    assert_operational_error(result, "failed to run git")


@pytest.mark.usefixtures("_set_invalid_git_timeout")
@pytest.mark.parametrize("command", [("lint",), ("packs", "lock")], ids="-".join)
def test_command_reports_one_line_when_a_setting_is_invalid(
    command: tuple[str, ...], consumer_project: CliProject
) -> None:
    lock_file = consumer_project.root / "rulepack.lock"
    assert not lock_file.exists()

    result = consumer_project.run(*command)

    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr.startswith("rulepack: RULEPACK_GIT_TIMEOUT: ")
    assert len(result.stderr.splitlines()) == 1
    assert not lock_file.exists()


@pytest.mark.usefixtures("_set_invalid_git_timeout")
def test_help_works_when_a_setting_is_invalid(repository_root: Path) -> None:
    result = run_command(
        command=[sys.executable, "-m", "rulepack", "--help"], cwd=repository_root
    )

    assert (result.returncode, result.stderr) == (0, "")
    assert "Usage: rulepack" in result.stdout


def test_command_names_the_path_when_the_file_system_refuses_a_write(
    git_project: CliProject,
) -> None:
    git_project.write_text("lint", "")

    result = git_project.run("init", "--local-checks")

    # The message quotes `lint` or a path below it, doubling Windows separators.
    assert_operational_error(result, repr(str(git_project.root / "lint"))[:-1])


@pytest.mark.usefixtures("_raise_key_error_from_config")
def test_cli_propagates_key_error_when_command_has_a_bug() -> None:
    with pytest.raises(KeyError, match="unexpected-bug"):
        main(["config"])
