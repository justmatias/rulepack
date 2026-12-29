from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand, RunScan
from tests.helpers.integration import publish_source, write_source


def test_lint_fails_when_a_git_pack_check_finds_a_violation(
    locked_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


def test_lint_passes_when_the_pack_check_is_disabled(
    *, locked_consumer: Path, append_config: Callable[[str], None], scan: RunScan
) -> None:
    append_config('\n[pack_overrides]\ndisable = ["sample-error"]\n')

    exit_code, report = scan(locked_consumer)

    assert (exit_code, report["scan"]["findings"]) == (0, [])


def test_lint_scans_with_a_path_source_when_the_folder_is_not_a_git_repo(
    path_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"
    assert not (path_consumer / "rulepack.lock").exists()


@pytest.mark.parametrize("number_like_text", ["1e3", "0o12"])
def test_lint_reports_findings_when_a_rule_regex_looks_like_a_yaml_number(
    *,
    number_like_text: str,
    source_work: Path,
    path_consumer: Path,
    user_home: Path,
    scan: RunScan,
) -> None:
    user_rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    user_rules.mkdir(parents=True)
    for rule_file in (
        source_work / "lint" / "rules" / "sample-error.yml",
        user_rules / "personal-error.yml",
    ):
        rule_file.write_text(
            f"id: {rule_file.stem}\nlanguage: Python\nseverity: error\n"
            f"message: Number\n"
            f"rule: {{kind: string_content, regex: '{number_like_text}'}}\n",
            encoding="utf-8",
        )
    (path_consumer / "target.py").write_text(
        f'value = "{number_like_text}"\n', encoding="utf-8"
    )

    exit_code, report = scan(path_consumer, "--personal-rules")

    assert exit_code == 1
    assert sorted(finding["rule"] for finding in report["scan"]["findings"]) == [
        "personal-error",
        "sample-error",
    ]


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_lint_uses_the_repo_check_when_it_has_a_pack_check_id(
    locked_consumer: Path, run_rulepack: RunCommand
) -> None:
    completed = run_rulepack("lint", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert "the repo's check sample-error replaces the pack check" in completed.stderr


@pytest.mark.usefixtures("_write_user_rules")
def test_lint_uses_the_pack_check_when_a_user_rule_shares_its_id(
    *, locked_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(locked_consumer, "--personal-rules")

    assert exit_code == 1
    findings = report["scan"]["findings"]
    assert sorted((finding["rule"], finding["message"]) for finding in findings) == [
        ("personal-error", "Personal rule finding"),
        (
            "sample-error",
            "Sample error check: name the exception instead of a bare `except:`",
        ),
    ]


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_lint_runs_the_pack_check_when_the_repo_check_with_its_id_is_ignored(
    *, locked_consumer: Path, local_ignore_file: Path, scan: RunScan
) -> None:
    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]

    local_ignore_file.unlink()
    exit_code, report = scan(locked_consumer)

    assert exit_code == 0
    assert report["scan"]["findings"] == []


def test_lint_rebuilds_the_pack_catalog_when_its_cache_entry_is_damaged(
    *,
    locked_consumer: Path,
    scan: RunScan,
    list_catalog_entries: Callable[[], list[Path]],
    damage_entry: Callable[[Path], None],
) -> None:
    scan(locked_consumer)
    [entry] = list_catalog_entries()
    stored = entry.read_bytes()

    damage_entry(entry)

    assert not entry.exists() or entry.read_bytes() != stored
    exit_code, report = scan(locked_consumer)
    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]
    assert entry.read_bytes() == stored


@pytest.mark.usefixtures("_write_file_at_catalog_directory")
def test_lint_runs_pack_checks_when_the_catalog_cache_cannot_be_written(
    *,
    locked_consumer: Path,
    scan: RunScan,
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"
    assert not list_catalog_entries()


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_lint_runs_the_pack_check_when_the_repo_check_is_ignored_after_caching(
    *,
    locked_consumer: Path,
    local_ignore_file: Path,
    scan: RunScan,
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    assert scan(locked_consumer)[0] == 0
    assert list_catalog_entries()

    local_ignore_file.write_text("local.yml\n", encoding="utf-8")

    exit_code, report = scan(locked_consumer)
    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


@pytest.mark.usefixtures("_write_shared_check")
def test_lint_replaces_the_cached_pack_check_when_a_shared_check_takes_its_id(
    *,
    locked_consumer: Path,
    shared_check_file: Path,
    scan: RunScan,
    list_catalog_entries: Callable[[], list[Path]],
) -> None:
    assert scan(locked_consumer)[0] == 1
    assert list_catalog_entries()

    shared_check_file.write_text(
        shared_check_file.read_text(encoding="utf-8").replace(
            "id: other-check", "id: sample-error"
        ),
        encoding="utf-8",
    )

    exit_code, report = scan(locked_consumer)
    assert (exit_code, report["scan"]["findings"]) == (0, [])


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id", "_write_user_rules")
def test_lint_runs_the_personal_rule_when_the_repo_check_with_its_id_is_ignored(
    *, locked_consumer: Path, scan: RunScan
) -> None:
    local_check = locked_consumer / "lint" / "rules" / "local.yml"
    local_check.write_text(
        local_check.read_text(encoding="utf-8").replace(
            "id: sample-error", "id: personal-error"
        ),
        encoding="utf-8",
    )
    exit_code, report = scan(locked_consumer, "--personal-rules")

    assert exit_code == 1
    assert sorted(finding["rule"] for finding in report["scan"]["findings"]) == [
        "personal-error",
        "sample-error",
    ]


def test_lint_fetches_the_locked_commits_when_the_cache_is_cold(
    *,
    tmp_path: Path,
    locked_consumer: Path,
    cache_directory: Path,
    run_rulepack: RunCommand,
    scan: RunScan,
) -> None:
    second = tmp_path / "second"
    write_source(root=second, packs={"errors": ["sample-warning"]})
    url = publish_source(second, tmp_path / "second.git")
    config = locked_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text().replace(
            '"team/python-core"', '"team/python-core", "second/errors"'
        )
        + f'\n[sources.second]\ngit = "{url}"\nref = "main"\n'
    )
    assert (
        run_rulepack("packs", "lock", working_directory=locked_consumer).returncode == 0
    )
    cache_directory.rename(tmp_path / "evicted-cache")

    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert {finding["rule"] for finding in report["scan"]["findings"]} == {
        "sample-error"
    }
    assert len(list(cache_directory.iterdir())) == 2


def test_lint_scans_changed_files_with_pack_checks_when_asked_for_changes(
    locked_consumer: Path, scan: RunScan
) -> None:
    (locked_consumer / "added.py").write_text(
        (locked_consumer / "target.py").read_text()
    )

    exit_code, report = scan(locked_consumer, "--changed", "--base-ref", "HEAD")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {"added.py"}


@pytest.mark.usefixtures("_break_pack_rule_tests")
def test_lint_scans_when_the_pack_rule_tests_are_broken(
    path_consumer: Path, scan: RunScan
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


def test_lint_preserves_a_pack_check_id_when_it_is_a_string_scalar(
    *, path_consumer: Path, scalar_check_id: str, scan: RunScan
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == scalar_check_id


def test_lint_runs_a_pack_check_when_only_a_hidden_local_check_matches_its_id(
    *, path_consumer: Path, source_work: Path, scan: RunScan
) -> None:
    lint_directory = path_consumer / "lint"
    hidden = lint_directory / "rules" / ".hidden"
    hidden.mkdir(parents=True)
    (lint_directory / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )
    check = source_work / "lint" / "rules" / "sample-error.yml"
    (hidden / check.name).write_bytes(check.read_bytes())

    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


def test_lint_fails_when_a_local_rule_file_is_not_valid_yaml(
    path_consumer: Path, run_rulepack: RunCommand
) -> None:
    rules = path_consumer / "lint" / "rules"
    rules.mkdir(parents=True)
    (rules / "broken.yml").write_text("id: [unclosed\n", encoding="utf-8")

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "while parsing a flow sequence" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_lint_runs_pack_checks_when_the_local_sgconfig_is_empty(
    path_consumer: Path, scan: RunScan
) -> None:
    (path_consumer / "lint").mkdir()
    (path_consumer / "lint" / "sgconfig.yml").touch()

    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


@pytest.mark.usefixtures("_write_sgconfig_without_test_directory")
def test_lint_names_the_sgconfig_when_a_test_config_has_no_test_directory(
    *,
    path_consumer: Path,
    sgconfig_without_test_directory: Path,
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert f"{sgconfig_without_test_directory.name}: " in completed.stderr
    assert "testConfigs.0.testDir: Field required" in completed.stderr
    assert "Traceback" not in completed.stderr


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
