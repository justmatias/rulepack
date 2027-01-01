import sys
from pathlib import Path

import pytest

from rulepack.adapters.cli import main
from tests.helpers.integration import run_command

from .helpers import CliProject, RunCommand, assert_operational_error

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


@pytest.mark.usefixtures("_write_violating_target", "_hide_ast_grep")
@pytest.mark.parametrize(
    "flags",
    [(), ("--json",), ("--changed", "--changed-lines")],
    ids=["text", "json", "changed-lines"],
)
def test_lint_reports_the_error_once_when_ast_grep_is_missing(
    flags: tuple[str, ...], lint_project: CliProject
) -> None:
    result = lint_project.run("lint", *flags)

    assert_operational_error(result, "rulepack: 'ast-grep' was not found")
    assert result.stderr.count("was not found") == 1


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


@pytest.mark.usefixtures("_feed_undecodable_payload")
def test_hook_stays_fail_open_when_stdin_cannot_be_decoded(
    run_rulepack: RunCommand,
) -> None:
    result = run_rulepack("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "rulepack hook: scan incomplete: 'utf-8' codec" in result.stderr


@pytest.mark.usefixtures(
    "_write_violating_target",
    "_feed_post_edit_payload",
    "_make_ast_grep_unlaunchable",
)
def test_hook_stays_fail_open_when_ast_grep_cannot_launch(
    lint_project: CliProject,
) -> None:
    result = lint_project.run("hook", "post-edit")

    assert result.returncode == 0
    assert result.stdout == ""
    assert "rulepack hook: scan incomplete:" in result.stderr
    assert "unlaunchable-ast-grep" in result.stderr


@pytest.mark.usefixtures(
    "_write_violating_target", "_feed_post_edit_payload", "_hide_ast_grep"
)
def test_hook_warns_once_and_exits_zero_when_ast_grep_is_missing(
    lint_project: CliProject,
) -> None:
    result = lint_project.run("hook", "post-edit")

    assert (result.returncode, result.stdout) == (0, "")
    assert result.stderr == "rulepack hook: scan incomplete: 'ast-grep' was not found\n"
