from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from rulepack import sgconfig
from rulepack.config import resolve_config
from rulepack.core.ports import SourceVcs
from rulepack.rules import merged_sgconfig, open_lint_sgconfig


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_open_lint_sgconfig_reads_each_rule_file_once_when_packs_and_user_rules_are_set(
    *, locked_consumer: Path, user_rules: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=locked_consumer)
    project_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()
    read = MagicMock(wraps=sgconfig.read_rule_documents)

    with (
        patch("rulepack.sgconfig.config.read_rule_documents", read),
        patch.object(merged_sgconfig, "read_rule_documents", read),
        open_lint_sgconfig(config=config, sources=source_vcs, user_rules=user_rules),
    ):
        reads = Counter(Path(call.args[0]).resolve() for call in read.call_args_list)

    assert reads[project_rule] == 1
    assert set(reads.values()) == {1}


@pytest.mark.usefixtures("_write_two_unsorted_pack_checks", "_append_severity_override")
def test_open_lint_sgconfig_writes_one_sorted_rule_file_when_two_checks_are_selected(
    path_consumer: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=path_consumer)

    with open_lint_sgconfig(config=config, sources=source_vcs) as (
        sgconfig_path,
        _,
    ):
        assert sgconfig_path is not None
        [rule_file] = (sgconfig_path.parent / "rules").iterdir()
        rules = list(yaml.safe_load_all(rule_file.read_text(encoding="utf-8")))

    assert [(rule["id"], rule["severity"]) for rule in rules] == [
        ("sample-error", "info"),
        ("sample-warning", "warning"),
    ]


@pytest.mark.usefixtures("_append_disabled_pack_check")
def test_open_lint_sgconfig_leaves_the_rule_folder_empty_when_no_check_is_selected(
    path_consumer: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=path_consumer)

    with open_lint_sgconfig(config=config, sources=source_vcs) as (
        sgconfig_path,
        _,
    ):
        assert sgconfig_path is not None
        assert not list((sgconfig_path.parent / "rules").iterdir())


def test_open_lint_sgconfig_reuses_the_repo_sgconfig_when_nothing_is_combined(
    standalone_sgconfig: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=standalone_sgconfig.parent.parent)
    sgconfig_text = standalone_sgconfig.read_text(encoding="utf-8")

    with open_lint_sgconfig(config=config, sources=source_vcs) as (
        sgconfig_path,
        _,
    ):
        assert sgconfig_path == standalone_sgconfig

    assert standalone_sgconfig.read_text(encoding="utf-8") == sgconfig_text


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_finishes(
    path_consumer: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=path_consumer)

    with open_lint_sgconfig(config=config, sources=source_vcs) as (
        sgconfig_path,
        _,
    ):
        assert sgconfig_path is not None
        generated = sgconfig_path.parent
        assert {path.name for path in generated.iterdir()} == {
            "rules",
            "sgconfig.yml",
        }

    assert not generated.exists()


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_fails(
    path_consumer: Path, source_vcs: SourceVcs
) -> None:
    config = resolve_config(start=path_consumer)
    generated: list[Path] = []

    def scan_and_fail() -> None:
        with open_lint_sgconfig(config=config, sources=source_vcs) as (
            sgconfig_path,
            _,
        ):
            assert sgconfig_path is not None
            assert sgconfig_path.is_file()
            generated.append(sgconfig_path.parent)
            raise LookupError

    with pytest.raises(LookupError):
        scan_and_fail()

    assert len(generated) == 1
    assert not generated[0].exists()
