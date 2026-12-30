from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import ScanProject

PACK_ERROR = (
    "sample-error",
    "Sample error check: name the exception instead of a bare `except:`",
)
PERSONAL_ERROR = ("personal-error", "Personal rule finding")


def test_scan_runs_the_pack_check_when_a_user_rule_shares_its_id(
    *, locked_consumer: Path, user_rules: Path, scan_project: ScanProject
) -> None:
    findings = scan_project(locked_consumer, user_rules=user_rules)

    assert findings == {PERSONAL_ERROR, PACK_ERROR}


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_scan_runs_the_pack_check_when_the_repo_check_with_its_id_is_ignored(
    *, locked_consumer: Path, local_ignore_file: Path, scan_project: ScanProject
) -> None:
    assert scan_project(locked_consumer) == {PACK_ERROR}

    local_ignore_file.unlink()

    assert scan_project(locked_consumer) == set()


@pytest.mark.usefixtures("_ignore_local_check_with_pack_id")
def test_scan_runs_the_personal_rule_when_the_repo_check_with_its_id_is_ignored(
    *, locked_consumer: Path, user_rules: Path, scan_project: ScanProject
) -> None:
    local_check = locked_consumer / "lint" / "rules" / "local.yml"
    local_check.write_text(
        local_check.read_text(encoding="utf-8").replace(
            "id: sample-error", "id: personal-error"
        ),
        encoding="utf-8",
    )

    findings = scan_project(locked_consumer, user_rules=user_rules)

    assert findings == {PERSONAL_ERROR, PACK_ERROR}


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_scan_runs_the_pack_check_when_the_repo_check_is_ignored_after_caching(
    *,
    locked_consumer: Path,
    local_ignore_file: Path,
    list_catalog_entries: Callable[[], list[Path]],
    scan_project: ScanProject,
) -> None:
    assert scan_project(locked_consumer) == set()
    assert list_catalog_entries()

    local_ignore_file.write_text("local.yml\n", encoding="utf-8")

    assert scan_project(locked_consumer) == {PACK_ERROR}


@pytest.mark.usefixtures("_write_shared_check")
def test_scan_replaces_the_cached_pack_check_when_a_shared_check_takes_its_id(
    *,
    locked_consumer: Path,
    shared_check_file: Path,
    list_catalog_entries: Callable[[], list[Path]],
    scan_project: ScanProject,
) -> None:
    assert scan_project(locked_consumer) == {PACK_ERROR}
    assert list_catalog_entries()

    shared_check_file.write_text(
        shared_check_file.read_text(encoding="utf-8").replace(
            "id: other-check", "id: sample-error"
        ),
        encoding="utf-8",
    )

    assert scan_project(locked_consumer) == set()


def test_scan_runs_a_pack_check_when_only_a_hidden_local_check_matches_its_id(
    *, path_consumer: Path, source_work: Path, scan_project: ScanProject
) -> None:
    lint_directory = path_consumer / "lint"
    hidden = lint_directory / "rules" / ".hidden"
    hidden.mkdir(parents=True)
    (lint_directory / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )
    check = source_work / "lint" / "rules" / "sample-error.yml"
    (hidden / check.name).write_bytes(check.read_bytes())

    assert scan_project(path_consumer) == {PACK_ERROR}


def test_scan_runs_pack_checks_when_the_local_sgconfig_is_empty(
    path_consumer: Path, scan_project: ScanProject
) -> None:
    (path_consumer / "lint").mkdir()
    (path_consumer / "lint" / "sgconfig.yml").touch()

    assert scan_project(path_consumer) == {PACK_ERROR}
