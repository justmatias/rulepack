from pathlib import Path
from typing import NoReturn

import pytest

from rulepack.rules import keep_scanned_files


def test_keep_scanned_files_keeps_only_files_a_rule_applies_to_when_ast_grep_answers(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    kept = keep_scanned_files(
        sgconfig=inspection_root / "sgconfig.yml",
        root=inspection_root,
        files=inspection_files,
    )

    assert kept == [
        inspection_root / "app.js",
        inspection_root / "page.html",
        inspection_root / "rule.mdc",
    ]


def test_keep_scanned_files_keeps_every_file_when_there_is_no_sgconfig(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    kept = keep_scanned_files(
        sgconfig=None, root=inspection_root, files=inspection_files
    )

    assert kept == inspection_files


def test_keep_scanned_files_keeps_every_file_when_the_sgconfig_cannot_load(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    kept = keep_scanned_files(
        sgconfig=inspection_root / "missing.yml",
        root=inspection_root,
        files=inspection_files,
    )

    assert kept == inspection_files


@pytest.mark.usefixtures("_remove_ast_grep")
def test_keep_scanned_files_keeps_every_file_when_ast_grep_is_missing(
    *, inspection_root: Path, inspection_files: list[Path]
) -> None:
    kept = keep_scanned_files(
        sgconfig=inspection_root / "sgconfig.yml",
        root=inspection_root,
        files=inspection_files,
    )

    assert kept == inspection_files


def test_keep_scanned_files_keeps_every_file_when_ast_grep_cannot_launch(
    *,
    monkeypatch: pytest.MonkeyPatch,
    inspection_root: Path,
    inspection_files: list[Path],
) -> None:
    def raise_launch_error(*, command: list[str], root: Path) -> NoReturn:
        raise OSError("[WinError 206] The filename or extension is too long")

    monkeypatch.setattr("rulepack.engine.run.run_tool", raise_launch_error)

    kept = keep_scanned_files(
        sgconfig=inspection_root / "sgconfig.yml",
        root=inspection_root,
        files=inspection_files,
    )

    assert kept == inspection_files


def test_keep_scanned_files_keeps_a_file_when_its_name_starts_with_a_dash(
    inspection_root: Path,
) -> None:
    dashed = inspection_root / "-dashed.js"
    dashed.write_text("debugger\n", encoding="utf-8")
    notes = inspection_root / "notes.md"

    kept = keep_scanned_files(
        sgconfig=inspection_root / "sgconfig.yml",
        root=inspection_root,
        files=[dashed, notes],
    )

    assert kept == [dashed]
