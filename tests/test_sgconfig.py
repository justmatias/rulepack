import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from rulepack.config import ConfigError
from rulepack.sgconfig import load_checks_root, read_sgconfig


def test_sgconfig_imports_when_pyyaml_has_no_libyaml() -> None:
    script = "import sys; sys.modules['yaml._yaml'] = None; import rulepack.sgconfig"

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr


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


def test_load_checks_root_returns_none_when_no_checks_exist(tmp_path: Path) -> None:
    assert load_checks_root(checks_dir=tmp_path) is None


def test_checks_root_open_config_removes_temporary_config_when_using_rules_layout(
    tmp_path: Path,
) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    checks_root = load_checks_root(checks_dir=tmp_path)
    assert checks_root is not None

    with checks_root.open_config() as opened:
        assert opened.is_file()
        assert yaml.safe_load(opened.read_text(encoding="utf-8")) == {
            "ruleDirs": [str(rules)]
        }
        temporary_dir = opened.parent

    assert not temporary_dir.exists()


@pytest.mark.usefixtures("_use_python_yaml_loader")
def test_sgconfig_reports_the_path_when_the_loader_rejects_the_text_at_once(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sgconfig.yml"
    path.write_text("ruleDirs: [\x07]\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        read_sgconfig(path)

    assert str(error.value).startswith(f"{path}: unacceptable character")
