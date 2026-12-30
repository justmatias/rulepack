from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from rulepack.adapters.engine import (
    ChecksRoot,
    Sgconfig,
    read_rule_documents,
    read_rule_test_documents,
)
from rulepack.core.errors import ConfigError


# Every reader parses a document the same way, so one reader covers the shapes.
@pytest.mark.parametrize(
    ("_write_invalid_rule", "read_rules"),
    [
        pytest.param("language: Python\n", "project", id="missing-id-project"),
        pytest.param("- id: example\n", "project", id="non-mapping-project"),
        pytest.param("id: 123\n", "project", id="numeric-id-project"),
        pytest.param("id: ''\n", "project", id="empty-id-project"),
        pytest.param("id: false\n", "project", id="boolean-id-project"),
        pytest.param("id: [example]\n", "project", id="list-id-project"),
        pytest.param(
            "id: sample\n---\n{}\n", "project", id="empty-second-document-project"
        ),
        pytest.param("language: Python\n", "pack", id="missing-id-pack"),
        pytest.param("language: Python\n", "pack-test", id="missing-id-pack-test"),
        pytest.param("language: Python\n", "user", id="missing-id-user"),
    ],
    indirect=True,
)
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

    assert yaml.safe_load(Sgconfig.read(path).dump_yaml()) == {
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

    config = yaml.safe_load(Sgconfig.read(path).dump_yaml())

    assert config["customLanguages"]["sample"] == {
        "libraryPath": {
            "x86_64-unknown-linux-gnu": str(tmp_path / "parsers/sample.so"),
            "aarch64-apple-darwin": str(tmp_path / "parsers/sample.dylib"),
        },
        "extensions": ["smp"],
    }


def test_checks_root_open_config_removes_temporary_config_when_using_rules_layout(
    tmp_path: Path,
) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    checks_root = ChecksRoot.load(checks_dir=tmp_path)
    assert checks_root is not None

    with checks_root.open_config() as opened:
        assert opened.is_file()
        assert yaml.safe_load(opened.read_text(encoding="utf-8")) == {
            "ruleDirs": [str(rules)]
        }
        temporary_dir = opened.parent

    assert not temporary_dir.exists()


def test_read_rule_documents_ignores_an_empty_document_when_the_file_ends_with_a_separator(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sample-error.yml"
    path.write_text(
        "id: sample-error\nlanguage: Python\nrule: {pattern: pass}\n---\n",
        encoding="utf-8",
    )

    assert [document.id for document in read_rule_documents(path)] == ["sample-error"]


def test_read_rule_test_documents_names_the_file_when_examples_are_not_a_list(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sample-error-test.yml"
    path.write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\ninvalid: run()\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match=r"sample-error-test\.yml: invalid:"):
        list(read_rule_test_documents(path))


@pytest.mark.parametrize(
    "case",
    [
        ("ruleDirs: rules", "ruleDirs: Input should be a valid list"),
        ("testConfigs: [{}]", "testConfigs.0.testDir: Field required"),
        (
            "testConfigs: [{test_dir: rule-tests}]",
            "testConfigs.0.testDir: Field required",
        ),
        (
            "testConfigs: [rule-tests]",
            (
                "testConfigs.0: Input should be a valid dictionary or instance of "
                "RuleTestConfig"
            ),
        ),
        (
            "customLanguages: {mojo: {}}",
            "customLanguages.mojo.libraryPath: Field required",
        ),
        (
            "customLanguages: {mojo: parser.so}",
            (
                "customLanguages.mojo: Input should be a valid dictionary or "
                "instance of CustomLanguage"
            ),
        ),
    ],
    ids=[
        "rule-dirs-not-a-list",
        "test-dir-missing",
        "test-dir-field-name",
        "test-config-not-a-mapping",
        "library-path-missing",
        "language-not-a-mapping",
    ],
)
def test_sgconfig_read_names_the_field_when_the_schema_is_invalid(
    tmp_path: Path, case: tuple[str, str]
) -> None:
    content, reason = case
    path = tmp_path / "sgconfig.yml"
    path.write_text(f"{content}\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        Sgconfig.read(path)

    assert str(error.value) == f"{path}: {reason}"
