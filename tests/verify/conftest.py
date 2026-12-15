import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import SAMPLE_CHECKS, write_source


@pytest.fixture
def lint_source_packs(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], source_work: Path
) -> Callable[[], tuple[int, dict[str, Any]]]:
    def run() -> tuple[int, dict[str, Any]]:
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
