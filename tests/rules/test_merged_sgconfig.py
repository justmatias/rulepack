from collections import Counter
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from rulepack import sgconfig
from rulepack.config import ConfigError, resolve_config
from rulepack.rules import merged_sgconfig, open_lint_sgconfig
from rulepack.sgconfig import read_sgconfig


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
