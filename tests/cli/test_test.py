import json
import subprocess
from collections.abc import Callable
from pathlib import Path

from tests.helpers import (
    INVERTED_SAMPLE_ERROR_TEST,
    write_consumer,
    write_failing_pack_source,
    write_local_rule_and_nested_test,
)


def test_rulepack_test_passes_when_local_nested_tests_pass_and_pack_fails(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    source = tmp_path / "source"
    write_failing_pack_source(source)
    consumer = tmp_path / "consumer"
    write_consumer(consumer, f'path = "{source.as_posix()}"\n')
    write_local_rule_and_nested_test(consumer)

    completed = run_rulepack("test", "--json", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "rule-tests": {"ok": True, "skipped": None, "findings": []}
    }


def test_rulepack_test_reports_when_no_local_tests_exist_and_ignores_dependencies(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    source = tmp_path / "source"
    write_failing_pack_source(source)
    consumer = tmp_path / "consumer"
    write_consumer(consumer, f'path = "{source.as_posix()}"\n')

    completed = run_rulepack("test", "--json", working_directory=consumer)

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


def test_consumer_lint_passes_when_dependency_rule_tests_fail(
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    source = tmp_path / "source"
    write_failing_pack_source(source)
    consumer = tmp_path / "consumer"
    write_consumer(consumer, f'path = "{source.as_posix()}"\n')
    (consumer / "target.py").write_text("x = 1\n", encoding="utf-8")

    completed = run_rulepack("lint", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
