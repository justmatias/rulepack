import io
import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import INVERTED_SAMPLE_ERROR_TEST, write_local_rule_and_nested_test


@pytest.mark.usefixtures("_invert_source_examples")
def test_rulepack_test_passes_when_local_nested_tests_pass_and_pack_fails(
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_local_rule_and_nested_test(path_consumer)

    completed = run_rulepack("test", "--json", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "rule-tests": {"ok": True, "skipped": None, "findings": []}
    }


@pytest.mark.usefixtures("_invert_source_examples")
def test_rulepack_test_reports_when_no_local_tests_exist_and_ignores_dependencies(
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("test", "--json", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert "no local rule tests found" in completed.stderr
    assert json.loads(completed.stdout) == {
        "rule-tests": {
            "ok": True,
            "skipped": "no local rule tests found",
            "findings": [],
        }
    }


def test_rulepack_test_fails_when_local_examples_are_inverted_and_passes_when_fixed(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    test_file = write_local_rule_and_nested_test(tmp_path)
    original = test_file.read_text(encoding="utf-8")
    test_file.write_text(INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8")

    failed = run_rulepack("test", working_directory=tmp_path)

    assert failed.returncode == 1
    assert "sample-error" in failed.stderr
    assert "x = 1" in failed.stderr

    test_file.write_text(original, encoding="utf-8")
    passed = run_rulepack("test", working_directory=tmp_path)

    assert passed.returncode == 0, passed.stderr


def test_rulepack_test_exits_two_when_config_is_invalid(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (tmp_path / ".rulepack.toml").write_text("unknown_key = true\n", encoding="utf-8")

    completed = run_rulepack("test", working_directory=tmp_path)

    assert completed.returncode == 2
    assert "rulepack test:" in completed.stderr


def test_rulepack_test_exits_two_when_configured_test_dir_is_missing(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_local_rule_and_nested_test(tmp_path)
    (tmp_path / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n  - testDir: rule-testz\n",
        encoding="utf-8",
    )

    completed = run_rulepack("test", working_directory=tmp_path)

    assert completed.returncode == 2
    assert "rulepack test:" in completed.stderr


@pytest.mark.usefixtures("_hide_ast_grep")
def test_rulepack_test_exits_two_when_ast_grep_is_missing(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_local_rule_and_nested_test(tmp_path)

    completed = run_rulepack("test", working_directory=tmp_path)

    assert completed.returncode == 2
    assert "'ast-grep' was not found" in completed.stderr


def test_rulepack_test_exits_two_when_test_yaml_is_malformed(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    test_file = write_local_rule_and_nested_test(tmp_path)
    test_file.write_text("id: [\n", encoding="utf-8")

    completed = run_rulepack("test", working_directory=tmp_path)

    assert completed.returncode == 2
    assert "rulepack test:" in completed.stderr


@pytest.mark.usefixtures("_invert_source_examples")
def test_consumer_lint_passes_when_dependency_rule_tests_fail(
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (path_consumer / "target.py").write_text("x = 1\n", encoding="utf-8")

    completed = run_rulepack("lint", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr


@pytest.mark.usefixtures("_invert_source_examples")
def test_consumer_hook_passes_when_dependency_rule_tests_fail(
    *,
    path_consumer: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (path_consumer / "target.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        "sys.stdin", io.StringIO(json.dumps({"tool_input": {"file_path": "target.py"}}))
    )

    completed = run_rulepack("hook", "post-edit", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
