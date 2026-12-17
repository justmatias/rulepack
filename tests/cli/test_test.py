import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from rulepack.lint import StepResult
from rulepack.verify import TEST_STEPS

from .helpers import assert_operational_error


def test_test_passes_when_the_checks_pass_their_tests(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test()

    assert exit_code == 0, report
    assert list(report) == list(TEST_STEPS)
    assert all(step["ok"] for step in report.values())


def test_test_passes_when_the_repo_code_has_findings(
    *,
    run_test: Callable[..., tuple[int, dict[str, Any]]],
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    shutil.copy(sample_error_file, lint_sandbox / "valid" / "zz_scan_target.py")

    exit_code, report = run_test()

    assert exit_code == 0, report
    assert "scan" not in report


def test_test_runs_given_steps_when_only_is_set(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_test("--only", "rules")

    assert list(report) == ["rules"]


def test_test_leaves_out_given_steps_when_skip_is_set(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_test("--skip", "rules")

    assert list(report) == ["fixtures", "packs"]


def test_test_preserves_step_order_when_only_lists_steps_out_of_order(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "packs", "rules")

    assert exit_code == 0, report
    assert list(report) == ["rules", "packs"]


@pytest.mark.usefixtures("_nest_failing_rule_test")
def test_test_runs_remaining_steps_in_order_when_an_earlier_step_fails(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test()

    assert exit_code == 1
    assert list(report) == list(TEST_STEPS)
    assert not report["rules"]["ok"]
    assert report["fixtures"]["ok"]
    assert report["packs"]["ok"]


def test_test_rejects_the_step_when_only_names_an_unknown_step(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> None:
    completed = run_rulepack(
        "test", "--only", "unknown", working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert "invalid choice: 'unknown'" in completed.stderr


def test_test_runs_remaining_steps_when_only_and_skip_overlap(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "rules", "fixtures", "--skip", "rules")

    assert exit_code == 0, report
    assert list(report) == ["fixtures"]
    assert (report["fixtures"]["ok"], report["fixtures"]["skipped"]) == (True, None)


def test_test_rejects_the_run_when_no_step_remains(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    empty_step_selection: tuple[str, ...],
) -> None:
    completed = run_rulepack("test", *empty_step_selection)

    assert_operational_error(
        completed,
        "no test step selected; --only and --skip must leave at least one of: "
        "rules, fixtures, packs",
    )


def test_rule_tests_are_skipped_when_repo_has_no_local_checks(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack(
        "test", "--json", "--only", "rules", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["rules"]["skipped"] == "no local checks in lint/"


@pytest.mark.usefixtures("_move_checks_to_custom_folder")
def test_rule_tests_run_when_checks_dir_is_custom(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "rules")

    assert exit_code == 0, report
    assert (report["rules"]["ok"], report["rules"]["skipped"]) == (True, None)


@pytest.mark.usefixtures("_write_broken_rule")
def test_fixtures_reports_the_ast_grep_error_when_a_rule_is_broken(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "fixtures")

    assert (exit_code, report["fixtures"]["ok"]) == (1, False)
    assert any("broken.yml" in line for line in report["fixtures"]["findings"])


@pytest.mark.usefixtures("_clean_invalid_fixtures")
def test_fixtures_fails_when_no_check_fires_on_invalid_fixtures(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "no check fired on the invalid fixtures: invalid"
    ]


def test_fixtures_reports_unmatched_entries_when_another_entry_matches(
    lint_sandbox: Path, run_test: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    clean_directory = lint_sandbox / "clean"
    clean_directory.mkdir()
    (clean_directory / "sample_error.py").write_text("x = 1\n", encoding="utf-8")
    (lint_sandbox / "clean.py").write_text("x = 1\n", encoding="utf-8")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            'invalid = ["invalid"]',
            'invalid = ["invalid", "invalid/sample_warning.py", "clean", "clean.py"]',
        ),
        encoding="utf-8",
    )

    exit_code, report = run_test("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "no check fired on the invalid fixtures: clean, clean.py"
    ]


@pytest.mark.usefixtures("_declare_missing_fixture")
def test_fixtures_fails_when_invalid_path_is_missing(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "fixtures")

    assert exit_code == 1
    assert report["fixtures"]["findings"] == [
        "[fixtures].invalid paths not found: missing"
    ]


def test_fixtures_is_skipped_when_no_invalid_paths_are_declared(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], git_repository: Path
) -> None:
    completed = run_rulepack(
        "test", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["fixtures"]["skipped"] == "no [fixtures].invalid paths"


def test_fixtures_fails_when_repo_has_no_checks(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    git_repository: Path,
    write_config: Callable[..., Path],
) -> None:
    (git_repository / "invalid").mkdir()
    write_config('[fixtures]\ninvalid = ["invalid"]\n')

    completed = run_rulepack(
        "test", "--json", "--only", "fixtures", working_directory=git_repository
    )

    assert completed.returncode == 1
    [finding] = json.loads(completed.stdout)["fixtures"]["findings"]
    assert finding.startswith("no check can fire on the invalid fixtures")


@pytest.mark.usefixtures("_write_sgconfig_without_tests_to_checks_dir")
def test_rule_tests_use_checks_dir_sgconfig_when_it_exists(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    _, report = run_test("--only", "rules")

    assert report["rules"]["skipped"] == "the sgconfig has no rule tests"


def test_rule_tests_run_when_test_directory_is_an_unquoted_scalar(
    *,
    unquoted_test_directory_name: str,
    lint_sandbox: Path,
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    checks_dir = lint_sandbox / "lint"
    test_directory = checks_dir / unquoted_test_directory_name
    test_directory.mkdir()
    (test_directory / "sample-error-test.yml").write_text(
        "id: sample-error\ninvalid: [value = 1]\n", encoding="utf-8"
    )
    (checks_dir / "sgconfig.yml").write_text(
        f"ruleDirs: [rules]\ntestConfigs: [{{testDir: {unquoted_test_directory_name}}}]\n",
        encoding="utf-8",
    )

    exit_code, report = run_test("--only", "rules")

    assert exit_code == 1
    result = StepResult.model_validate(report["rules"])
    assert any(message.startswith("FAIL sample-error") for message in result.messages)


@pytest.mark.usefixtures("_nest_failing_rule_test")
def test_rule_tests_fail_when_a_failing_test_is_in_a_subfolder(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "rules")

    assert exit_code == 1
    assert not report["rules"]["ok"]
    assert any("sample-error" in line for line in report["rules"]["findings"])


@pytest.mark.usefixtures("_remove_rule_tests_leaving_a_subfolder")
def test_rule_tests_skip_when_the_test_tree_has_no_yaml(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "rules")

    assert (exit_code, report["rules"]["skipped"]) == (
        0,
        "the sgconfig has no rule tests",
    )


@pytest.mark.usefixtures("_stage_scan_files")
def test_fixtures_pass_when_names_contain_special_characters(
    run_test: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = run_test("--only", "fixtures")

    assert exit_code == 0, report
    assert StepResult.model_validate(report["fixtures"]).ok
