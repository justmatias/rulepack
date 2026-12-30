from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from rulepack.adapters.engine import AstGrepPreparedScanner, read_rule_documents
from tests.helpers.integration import write_local_check_with_pack_id

from .helpers import OpenScanner


def test_scanner_reads_each_rule_file_once_when_packs_and_user_rules_are_set(
    *, path_consumer: Path, user_rules: Path, open_scanner: OpenScanner
) -> None:
    write_local_check_with_pack_id(path_consumer)
    project_rule = (path_consumer / "lint" / "rules" / "local.yml").resolve()
    read = MagicMock(wraps=read_rule_documents)

    with (
        patch("rulepack.adapters.engine.ast_grep.sgconfig.read_rule_documents", read),
        patch("rulepack.adapters.engine.ast_grep.engine.read_rule_documents", read),
        patch("rulepack.adapters.engine.ast_grep.discovery.read_rule_documents", read),
        open_scanner(path_consumer, user_rules=user_rules),
    ):
        reads = Counter(Path(call.args[0]).resolve() for call in read.call_args_list)

    assert reads[project_rule] == 1
    assert set(reads.values()) == {1}


@pytest.mark.usefixtures("_write_two_unsorted_pack_checks", "_append_severity_override")
def test_scanner_writes_one_sorted_rule_file_when_two_checks_are_selected(
    path_consumer: Path, open_scanner: OpenScanner
) -> None:
    with open_scanner(path_consumer) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        [rule_file] = (scanner.sgconfig.parent / "rules").iterdir()
        rules = list(yaml.safe_load_all(rule_file.read_text(encoding="utf-8")))

    assert [(rule["id"], rule["severity"]) for rule in rules] == [
        ("sample-error", "info"),
        ("sample-warning", "warning"),
    ]


@pytest.mark.usefixtures("_append_disabled_pack_check")
def test_scanner_leaves_the_rule_folder_empty_when_no_check_is_selected(
    path_consumer: Path, open_scanner: OpenScanner
) -> None:
    with open_scanner(path_consumer) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        assert not list((scanner.sgconfig.parent / "rules").iterdir())


def test_scanner_reuses_the_repo_sgconfig_when_nothing_is_combined(
    standalone_sgconfig: Path, open_scanner: OpenScanner
) -> None:
    sgconfig_text = standalone_sgconfig.read_text(encoding="utf-8")

    with open_scanner(standalone_sgconfig.parent.parent) as (scanner, _):
        assert scanner == AstGrepPreparedScanner(sgconfig=standalone_sgconfig)

    assert standalone_sgconfig.read_text(encoding="utf-8") == sgconfig_text


def test_scanner_removes_the_generated_files_when_the_scan_finishes(
    path_consumer: Path, open_scanner: OpenScanner
) -> None:
    with open_scanner(path_consumer) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        generated = scanner.sgconfig.parent
        assert {path.name for path in generated.iterdir()} == {
            "rules",
            "sgconfig.yml",
        }

    assert not generated.exists()


def test_scanner_removes_the_generated_files_when_the_scan_fails(
    path_consumer: Path, open_scanner: OpenScanner
) -> None:
    generated: list[Path] = []

    def scan_and_fail() -> None:
        with open_scanner(path_consumer) as (scanner, _):
            assert isinstance(scanner, AstGrepPreparedScanner)
            assert scanner.sgconfig.is_file()
            generated.append(scanner.sgconfig.parent)
            raise LookupError

    with pytest.raises(LookupError):
        scan_and_fail()

    assert len(generated) == 1
    assert not generated[0].exists()
