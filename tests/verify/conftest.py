import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests import SAMPLE_CHECKS, write_source


@pytest.fixture(params=["on", "off", "yes", "no", "2024-01-01", "0o7"])
def unquoted_test_directory_name(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def run_test(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "test", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture
def _clean_invalid_fixtures(lint_sandbox: Path) -> None:
    for path in (lint_sandbox / "invalid").rglob("*.py"):
        path.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def _declare_missing_fixture(declare_invalid_fixture: Callable[[str], None]) -> None:
    declare_invalid_fixture("missing")


@pytest.fixture
def _write_sgconfig_without_tests_to_checks_dir(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )


@pytest.fixture
def _nest_failing_rule_test(lint_sandbox: Path) -> None:
    """Move the rule tests one folder down and make sample-error's test fail."""
    tests = lint_sandbox / "lint" / "rule-tests"
    nested = tests / "nested"
    nested.mkdir()
    for path in tests.glob("*.yml"):
        path.rename(nested / path.name)
    test = nested / "sample-error-test.yml"
    bare_except = "valid:\n  - |\n    try:\n        run()\n    except:\n        pass"
    test.write_text(
        test.read_text(encoding="utf-8").replace("valid:", bare_except, 1),
        encoding="utf-8",
    )


@pytest.fixture
def _remove_rule_tests_leaving_a_subfolder(lint_sandbox: Path) -> None:
    tests = lint_sandbox / "lint" / "rule-tests"
    for path in tests.glob("*.yml"):
        path.unlink()
    (tests / "nested").mkdir()


@pytest.fixture
def lint_source_packs(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], source_work: Path
) -> Callable[[], tuple[int, dict]]:
    def run() -> tuple[int, dict]:
        completed = run_rulepack(
            "test", "--only", "packs", "--json", working_directory=source_work
        )
        assert "Traceback" not in completed.stderr
        return completed.returncode, json.loads(completed.stdout)["packs"]

    return run


@pytest.fixture
def _list_missing_check(source_work: Path) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "core": []})
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "checks = []", 'checks = ["typo-check"]'
        ),
        encoding="utf-8",
    )


@pytest.fixture
def _rename_check_file(source_work: Path) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.rename(check.with_name("different.yaml"))


@pytest.fixture
def _add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )


@pytest.fixture
def _mark_unlisted_check_private(
    _add_unlisted_check: None,  # pylint: disable=unused-argument  # the check exists first
    source_work: Path,
) -> None:
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"]},
        manifest='private = ["sample-warning"]\n',
    )


@pytest.fixture
def _require_examples(source_work: Path) -> None:
    (source_work / ".rulepack.toml").write_text(
        "[source_lint]\nrequire_examples = true\n", encoding="utf-8"
    )


@pytest.fixture
def _export_check_without_tests(source_work: Path) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-error", "sample-warning"]}
    )
    (source_work / "lint" / "rule-tests" / "sample-warning-test.yml").unlink()


@pytest.fixture(params=["", "invalid: true\n"], ids=["missing", "not-a-list"])
def _remove_invalid_examples(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(
        test.read_text(encoding="utf-8").partition("invalid:")[0] + request.param,
        encoding="utf-8",
    )


@pytest.fixture
def _split_examples_across_nested_files(source_work: Path) -> None:
    """sample-error's valid case in one file, its invalid case in another's second document."""
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid: ['x = 1']\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: private-check\nvalid: ['x = 1']\n---\n"
        "id: sample-error\ninvalid: ['try: run()\nexcept: pass']\n",
        encoding="utf-8",
    )


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    try:
        (source_work / "lint" / "rule-tests" / "linked.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")
