from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from rulepack import sgconfig
from rulepack.config import resolve_config
from rulepack.rules import merged_sgconfig, open_lint_sgconfig


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_open_lint_sgconfig_reads_each_rule_file_once_when_packs_and_user_rules_are_set(
    locked_consumer: Path, user_rules: Path
) -> None:
    config = resolve_config(start=locked_consumer)
    project_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()
    read = MagicMock(wraps=sgconfig.read_rule_documents)

    with (
        patch.object(sgconfig, "read_rule_documents", read),
        patch.object(merged_sgconfig, "read_rule_documents", read),
        open_lint_sgconfig(config=config, user_rules=user_rules),
    ):
        reads = Counter(Path(call.args[0]).resolve() for call in read.call_args_list)

    assert reads[project_rule] == 1
    assert set(reads.values()) == {1}


def test_open_lint_sgconfig_reuses_the_repo_sgconfig_when_nothing_is_combined(
    standalone_sgconfig: Path,
) -> None:
    config = resolve_config(start=standalone_sgconfig.parent.parent)
    sgconfig_text = standalone_sgconfig.read_text(encoding="utf-8")

    with open_lint_sgconfig(config=config) as opened:
        assert opened.path == standalone_sgconfig

    assert standalone_sgconfig.read_text(encoding="utf-8") == sgconfig_text


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_finishes(
    path_consumer: Path,
) -> None:
    config = resolve_config(start=path_consumer)

    with open_lint_sgconfig(config=config) as opened:
        assert opened.path is not None
        generated = opened.path.parent
        assert {path.name for path in generated.iterdir()} == {
            "rules",
            "sgconfig.yml",
        }

    assert not generated.exists()


def test_open_lint_sgconfig_removes_the_generated_files_when_the_scan_fails(
    path_consumer: Path,
) -> None:
    config = resolve_config(start=path_consumer)
    generated: list[Path] = []

    def scan_and_fail() -> None:
        with open_lint_sgconfig(config=config) as opened:
            assert opened.path is not None
            assert opened.path.is_file()
            generated.append(opened.path.parent)
            raise LookupError

    with pytest.raises(LookupError):
        scan_and_fail()

    assert len(generated) == 1
    assert not generated[0].exists()
