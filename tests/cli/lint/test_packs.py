from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand, RunScan


def test_lint_fails_when_a_git_pack_check_finds_a_violation(
    locked_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


def test_lint_scans_with_a_path_source_when_the_folder_is_not_a_git_repo(
    path_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"
    assert not (path_consumer / "rulepack.lock").exists()


def test_lint_scans_changed_files_with_pack_checks_when_asked_for_changes(
    locked_consumer: Path, scan: RunScan
) -> None:
    (locked_consumer / "added.py").write_text(
        (locked_consumer / "target.py").read_text()
    )

    exit_code, report = scan(locked_consumer, "--changed", "--base-ref", "HEAD")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {"added.py"}


@pytest.mark.usefixtures("_remove_manifest")
def test_lint_exits_with_code_2_and_no_traceback_when_a_pack_error_occurs(
    path_consumer: Path, run_rulepack: RunCommand
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "has no packs.toml" in completed.stderr
    assert "Traceback" not in completed.stderr


@pytest.mark.usefixtures("_write_new_file_and_local_print_check")
def test_scan_modes_report_the_same_rules_when_the_config_overrides_a_pack_rule(
    *,
    append_config: Callable[[str], None],
    report_rules_per_mode: Callable[[], list[set[tuple[str, str]]]],
    rule_selection_case: tuple[str, set[tuple[str, str]]],
) -> None:
    config, expected = rule_selection_case
    before = report_rules_per_mode()

    append_config(config)

    assert before == [{("local-print", "warning"), ("sample-error", "error")}] * 3
    assert report_rules_per_mode() == [expected] * 3
