import json
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import yaml

from rulepack.cli import lint as cli
from rulepack.config import ConfigError, resolve_config
from rulepack.rules import (
    iter_pack_test_documents_by_file,
    merged_sgconfig,
    open_lint_sgconfig,
    pack_cases,
)
from rulepack.sgconfig import read_sgconfig
from tests import (
    publish_source,
    run_git,
    write_source,
)


@pytest.mark.usefixtures("_write_invalid_rule")
def test_rule_readers_report_the_path_when_a_document_is_invalid(
    *, invalid_rule_path: Path, read_rules: Callable[[], object]
) -> None:
    with pytest.raises(ConfigError) as error:
        read_rules()

    assert str(error.value) == (
        f"{invalid_rule_path}: every rule document needs a non-empty string id"
    )


@pytest.mark.usefixtures("_write_non_utf8_rule")
def test_rule_readers_report_the_path_when_a_rule_file_is_not_utf8(
    *, invalid_rule_path: Path, read_rules: Callable[[], object]
) -> None:
    with pytest.raises(ConfigError) as error:
        read_rules()

    assert str(error.value) == f"{invalid_rule_path}: expected UTF-8 encoded YAML"


def test_sgconfig_paths_are_absolute_when_the_file_has_relative_ones(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sgconfig.yml"
    path.write_text(
        "ruleDirs: [rules]\n"
        "utilDirs: [utils]\n"
        "testConfigs: [{testDir: rule-tests}]\n"
        "customLanguages: {sample: {libraryPath: sample.so, extensions: [smp]}}\n",
        encoding="utf-8",
    )

    assert yaml.safe_load(read_sgconfig(path).dump_yaml()) == {
        "ruleDirs": [str(tmp_path / "rules")],
        "utilDirs": [str(tmp_path / "utils")],
        "testConfigs": [{"testDir": str(tmp_path / "rule-tests")}],
        "customLanguages": {
            "sample": {
                "libraryPath": str(tmp_path / "sample.so"),
                "extensions": ["smp"],
            }
        },
    }


def test_sgconfig_resolves_library_paths_when_they_are_keyed_by_platform(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sgconfig.yml"
    path.write_text(
        "customLanguages:\n"
        "  sample:\n"
        "    libraryPath:\n"
        "      x86_64-unknown-linux-gnu: parsers/sample.so\n"
        "      aarch64-apple-darwin: parsers/sample.dylib\n"
        "    extensions: [smp]\n",
        encoding="utf-8",
    )

    config = yaml.safe_load(read_sgconfig(path).dump_yaml())

    assert config["customLanguages"]["sample"] == {
        "libraryPath": {
            "x86_64-unknown-linux-gnu": str(tmp_path / "parsers/sample.so"),
            "aarch64-apple-darwin": str(tmp_path / "parsers/sample.dylib"),
        },
        "extensions": ["smp"],
    }


def test_lint_fails_when_a_git_pack_check_finds_a_violation(
    locked_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    exit_code, report = scan(locked_consumer)

    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


def test_lint_passes_when_the_pack_check_is_disabled(
    *,
    locked_consumer: Path,
    append_config: Callable[[str], None],
    scan: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    append_config('\n[pack_overrides]\ndisable = ["sample-error"]\n')

    exit_code, report = scan(locked_consumer)

    assert (exit_code, report["scan"]["findings"]) == (0, [])


def test_lint_fails_when_an_override_names_an_unknown_check(
    *,
    locked_consumer: Path,
    append_config: Callable[[str], None],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    append_config('\n[pack_overrides]\ndisable = ["no-such-check"]\n')

    completed = run_rulepack("lint", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "unknown checks: no-such-check" in completed.stderr


def test_lint_rejects_overrides_when_no_packs_are_selected(
    *,
    empty_pack_selection: str,
    unknown_check_override: str,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_source(root=source_work, packs={})
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            '["team/python-core"]', empty_pack_selection
        )
        + f"\n[pack_overrides]\n{unknown_check_override}\n",
        encoding="utf-8",
    )

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "pack_overrides: unknown checks: missing" in completed.stderr


def test_test_runs_the_pack_rule_tests_when_a_pack_is_selected(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["rules"] == {
        "ok": True,
        "skipped": None,
        "findings": [],
    }


def test_lint_scans_with_a_path_source_when_the_folder_is_not_a_git_repo(
    path_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"
    assert not (path_consumer / "rulepack.lock").exists()


def test_pack_tests_combine_only_matching_ids_when_directories_overlap(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "tests"
    nested = parent / "sub"
    other = tmp_path / "other"
    nested.mkdir(parents=True)
    other.mkdir()
    (nested / "cases.yml").write_text(
        "id: outer\n---\nid: inner\n---\nid: unrelated\n", encoding="utf-8"
    )

    with patch.object(
        pack_cases, "read_rule_documents", wraps=pack_cases.read_rule_documents
    ) as read:
        files = iter_pack_test_documents_by_file(
            {parent: {"outer"}, nested: {"inner"}, other: {"unrelated"}},
            source_root=tmp_path,
        )
        ids = [[case.id for case in cases] for cases in files]

    assert ids == [["outer", "inner"]]
    read.assert_called_once_with((nested / "cases.yml").resolve())


@pytest.mark.usefixtures("_require_examples")
def test_source_and_consumer_verification_pass_when_rule_test_links_to_sibling_dir(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    original = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    sibling = source_work / "lint" / "shared-tests" / "sample-error-test.yml"
    sibling.parent.mkdir()
    original.rename(sibling)
    try:
        original.symlink_to(sibling)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")

    source_result = run_rulepack(
        "test", "--only", "packs", "--json", working_directory=source_work
    )
    consumer_result = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=path_consumer
    )

    assert source_result.returncode == 0, source_result.stderr
    assert json.loads(source_result.stdout)["packs"]["findings"] == []
    assert consumer_result.returncode == 0, consumer_result.stderr
    assert json.loads(consumer_result.stdout)["rules"]["findings"] == []


@pytest.mark.usefixtures("_link_rule_test_outside", "_require_examples")
def test_source_and_consumer_verification_fail_when_rule_test_links_outside_source(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    source_result = run_rulepack(
        "test", "--only", "packs", "--json", working_directory=source_work
    )
    consumer_result = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=path_consumer
    )

    assert source_result.returncode == 1
    assert (
        "rule test escapes the source"
        in json.loads(source_result.stdout)["packs"]["findings"][0]
    )
    assert consumer_result.returncode == 2
    assert "rule test escapes the source" in consumer_result.stderr


@pytest.mark.usefixtures("_move_source_checks_to_custom_folder")
def test_test_runs_pack_tests_once_when_custom_directories_overlap(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    checks = source_work / "custom"
    (checks / "sgconfig.yml").write_text(
        "ruleDirs: [empty, rules]\ntestConfigs: [{testDir: empty}, "
        "{testDir: rule-tests}, {testDir: rule-tests/sub}]\n",
        encoding="utf-8",
    )
    (checks / "empty").mkdir()
    rule = checks / "rules" / "sample-error.yml"
    rule.rename(rule.with_name("different.yaml"))
    case = checks / "rule-tests" / "sample-error-test.yml"
    nested = case.parent / "sub"
    nested.mkdir()
    examples = [
        {"id": "sample-error", "invalid": ["pass"]},
        {"id": "sample-error", "valid": ["pass"]},
    ]
    case.write_text(yaml.safe_dump_all(examples), encoding="utf-8")
    shutil.copy(case, nested)

    config = resolve_config(start=path_consumer)
    with open_lint_sgconfig(config=config, include_tests=True) as opened:
        assert opened.path is not None
        generated = (opened.path.parent / "tests").glob("*.yml")
        assert [
            list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
            for path in generated
        ] == [examples, examples]

    completed = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=path_consumer
    )

    assert completed.returncode == 1, completed.stderr
    result = json.loads(completed.stdout)["rules"]
    assert not result["ok"]
    assert any("sample-error" in finding for finding in result["findings"])


@pytest.mark.usefixtures("_move_source_checks_to_custom_folder")
def test_lint_runs_pack_checks_when_source_sets_checks_dir_without_sgconfig(
    path_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


def test_lint_fails_with_the_lock_message_when_the_lock_is_missing(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", working_directory=consumer)

    assert completed.returncode == 2
    assert "run `rulepack packs lock`" in completed.stderr
    assert not (consumer / "rulepack.lock").exists()


def test_lint_fails_with_the_lock_message_when_the_ref_changed(
    *,
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(config.read_text().replace('ref = "main"', 'ref = "other"'))

    completed = run_rulepack("lint", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "run `rulepack packs lock`" in completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


def test_lint_runs_every_pack_of_the_source_when_the_selection_is_a_wildcard(
    *,
    path_consumer: Path,
    source_work: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"], "style": ["sample-warning"]},
    )
    (path_consumer / "greeting.py").write_text('print("hi")\n', encoding="utf-8")
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", "team/*"),
        encoding="utf-8",
    )

    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert Counter(finding["rule"] for finding in report["scan"]["findings"]) == {
        "sample-error": 1,
        "sample-warning": 1,
    }


def test_lint_names_both_packs_when_two_packs_define_the_same_check(
    *,
    tmp_path: Path,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_source(root=tmp_path / "other", packs={"errors": ["sample-error"]})
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text().replace(
            '"team/python-core"', '"team/python-core", "other/errors"'
        )
        + '\n[sources.other]\npath = "../other"\n'
    )

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "'team/python-core'" in completed.stderr
    assert "'other/errors'" in completed.stderr


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_lint_uses_the_repo_check_when_it_has_a_pack_check_id(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert "the repo's check sample-error replaces the pack check" in completed.stderr


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_open_lint_sgconfig_reads_each_rule_file_once_when_packs_and_user_rules_are_set(
    locked_consumer: Path, user_rules: Path
) -> None:
    config = resolve_config(start=locked_consumer)
    project_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()

    with (
        patch.object(
            merged_sgconfig,
            "read_rule_documents",
            wraps=merged_sgconfig.read_rule_documents,
        ) as read,
        open_lint_sgconfig(config=config, include_tests=True, user_rules=user_rules),
    ):
        reads = Counter(Path(call.args[0]).resolve() for call in read.call_args_list)

    assert reads[project_rule] == 1
    assert set(reads.values()) == {1}


def test_lint_uses_the_pack_check_when_a_user_rule_shares_its_id(
    *, locked_consumer: Path, user_rules: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(argv=["--json"], start=locked_consumer, user_rules=user_rules)

    assert exit_code == 1
    findings = json.loads(capsys.readouterr().out)["scan"]["findings"]
    assert sorted((finding["rule"], finding["message"]) for finding in findings) == [
        ("personal-error", "Personal rule finding"),
        (
            "sample-error",
            "Sample error check: name the exception instead of a bare `except:`",
        ),
    ]


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_lint_runs_the_pack_check_when_the_repo_check_with_its_id_is_ignored(
    *,
    locked_consumer: Path,
    local_ignore_file: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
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


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_lint_runs_the_personal_rule_when_the_repo_check_with_its_id_is_ignored(
    *, locked_consumer: Path, user_rules: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    local_check = locked_consumer / "lint" / "rules" / "local.yml"
    local_check.write_text(
        local_check.read_text(encoding="utf-8").replace(
            "id: sample-error", "id: personal-error"
        ),
        encoding="utf-8",
    )

    exit_code = cli.main(argv=["--json"], start=locked_consumer, user_rules=user_rules)

    assert exit_code == 1
    findings = json.loads(capsys.readouterr().out)["scan"]["findings"]
    assert sorted(finding["rule"] for finding in findings) == [
        "personal-error",
        "sample-error",
    ]


def test_lint_fetches_the_locked_commits_when_the_cache_is_cold(
    *,
    tmp_path: Path,
    locked_consumer: Path,
    cache_directory: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    scan: Callable[..., tuple[int, dict[str, Any]]],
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
    locked_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    (locked_consumer / "added.py").write_text(
        (locked_consumer / "target.py").read_text()
    )

    exit_code, report = scan(locked_consumer, "--changed", "--base-ref", "HEAD")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {"added.py"}


def test_lint_scans_index_content_when_a_file_is_partially_staged(
    *,
    locked_consumer: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
    staged_filename: str,
) -> None:
    path = locked_consumer / staged_filename
    path.write_bytes((locked_consumer / "target.py").read_bytes())
    run_git(locked_consumer, "add", "--", path.name)
    path.write_text("pass\n", encoding="utf-8")

    exit_code, report = scan(locked_consumer, "--changed", "--staged")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {path.name}
    assert path.read_text(encoding="utf-8") == "pass\n"


def test_lint_scans_each_files_own_index_content_when_several_are_staged(
    locked_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    violation = (locked_consumer / "target.py").read_bytes()
    clean, violating = locked_consumer / "a_clean.py", locked_consumer / "b_bad.py"
    clean.write_text("pass\n", encoding="utf-8")
    violating.write_bytes(violation)
    run_git(locked_consumer, "add", "--", clean.name, violating.name)
    clean.write_bytes(violation)
    violating.write_text("pass\n", encoding="utf-8")

    exit_code, report = scan(locked_consumer, "--changed", "--staged")

    assert exit_code == 1
    assert {finding["file"] for finding in report["scan"]["findings"]} == {"b_bad.py"}


@pytest.mark.usefixtures("_write_pack_rule_without_id")
def test_lint_names_the_file_when_a_pack_rule_has_no_id(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert (
        "sample-error.yml: every rule document needs a non-empty string id"
        in completed.stderr
    )


@pytest.mark.usefixtures("_break_pack_rule_tests")
def test_lint_scans_when_the_pack_rule_tests_are_broken(
    path_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


@pytest.mark.usefixtures("_write_pack_rule_test_as_a_list")
def test_test_names_the_file_when_a_pack_rule_test_is_not_a_mapping(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("test", "--only", "rules", working_directory=path_consumer)

    assert completed.returncode == 2
    assert (
        "sample-error-test.yml: every rule document needs a non-empty string id"
        in completed.stderr
    )


def test_test_runs_pack_rule_tests_when_the_filename_differs_from_the_id(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").rename(tests / "bare-except-cases.yaml")

    completed = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["rules"]["skipped"] is None


def test_lint_preserves_a_pack_check_id_when_it_is_a_string_scalar(
    *,
    path_consumer: Path,
    scalar_check_id: str,
    scan: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == scalar_check_id


def test_lint_runs_a_pack_check_when_only_a_hidden_local_check_matches_its_id(
    *,
    path_consumer: Path,
    source_work: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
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


def test_lint_fails_when_a_source_file_is_invalid(
    *,
    path_consumer: Path,
    broken_source_message: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert broken_source_message in completed.stderr
    assert "Traceback" not in completed.stderr


def test_lint_fails_when_the_selected_pack_name_is_invalid(
    *,
    path_consumer: Path,
    invalid_pack_message: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert invalid_pack_message in completed.stderr


@pytest.mark.usefixtures("_remove_manifest")
def test_lint_fails_when_the_source_has_no_manifest(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "has no packs.toml" in completed.stderr


def test_lint_fails_when_two_source_files_define_the_same_check(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    rules = source_work / "lint" / "rules"
    shutil.copy(rules / "sample-error.yml", rules / "copy.yml")

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "duplicate check id 'sample-error'" in completed.stderr


def test_lint_ignores_an_empty_document_when_it_is_in_a_pack_rule_file(
    *,
    path_consumer: Path,
    source_work: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
) -> None:
    rule = source_work / "lint" / "rules" / "sample-error.yml"
    rule.write_text(rule.read_text(encoding="utf-8") + "---\n", encoding="utf-8")

    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


def test_test_ignores_pack_rule_tests_when_they_are_empty_or_for_other_checks(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    tests = source_work / "lint" / "rule-tests"
    (tests / "empty-test.yml").write_text("---\n", encoding="utf-8")
    (tests / "other-test.yml").write_text(
        "id: other\ninvalid: [pass]\n", encoding="utf-8"
    )

    completed = run_rulepack(
        "test", "--only", "rules", "--json", working_directory=path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["rules"]["skipped"] is None


def test_lint_fails_when_a_local_rule_file_is_not_valid_yaml(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    rules = path_consumer / "lint" / "rules"
    rules.mkdir(parents=True)
    (rules / "broken.yml").write_text("id: [unclosed\n", encoding="utf-8")

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "while parsing a flow sequence" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_lint_runs_pack_checks_when_the_local_sgconfig_is_empty(
    path_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> None:
    (path_consumer / "lint").mkdir()
    (path_consumer / "lint" / "sgconfig.yml").touch()

    exit_code, report = scan(path_consumer)

    assert exit_code == 1
    assert report["scan"]["findings"][0]["rule"] == "sample-error"


def test_lint_rejects_the_rule_directory_when_it_escapes_the_source(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../../outside]\n", encoding="utf-8"
    )

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "ruleDir escapes the source" in completed.stderr


@pytest.mark.usefixtures("_link_source_sgconfig_outside")
def test_lint_rejects_the_source_sgconfig_when_it_links_outside_the_source(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "sgconfig escapes the source" in completed.stderr


@pytest.mark.usefixtures("_write_sgconfig_without_test_directory")
def test_lint_names_the_sgconfig_when_a_test_config_has_no_test_directory(
    *,
    path_consumer: Path,
    sgconfig_without_test_directory: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 2
    assert f"{sgconfig_without_test_directory.name}: " in completed.stderr
    assert "testConfigs.0.testDir\n  Field required" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_open_lint_sgconfig_reuses_the_repo_sgconfig_when_nothing_is_combined(
    standalone_sgconfig: Path,
) -> None:
    config = resolve_config(start=standalone_sgconfig.parent.parent)
    sgconfig_text = standalone_sgconfig.read_text(encoding="utf-8")

    with open_lint_sgconfig(config=config, include_tests=True) as opened:
        assert opened.path == standalone_sgconfig

    assert standalone_sgconfig.read_text(encoding="utf-8") == sgconfig_text


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_finishes(
    path_consumer: Path,
) -> None:
    config = resolve_config(start=path_consumer)

    with open_lint_sgconfig(config=config, include_tests=True) as opened:
        assert opened.path is not None
        generated = opened.path.parent
        assert {path.name for path in generated.iterdir()} == {
            "rules",
            "sgconfig.yml",
            "tests",
        }

    assert not generated.exists()


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_fails(
    path_consumer: Path,
) -> None:
    config = resolve_config(start=path_consumer)
    generated: list[Path] = []

    def scan_and_fail() -> None:
        with open_lint_sgconfig(config=config, include_tests=True) as opened:
            assert opened.path is not None
            assert opened.path.is_file()
            generated.append(opened.path.parent)
            raise LookupError

    with pytest.raises(LookupError):
        scan_and_fail()

    assert len(generated) == 1
    assert not generated[0].exists()
