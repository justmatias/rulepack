import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from rulepack.adapters.engine.ast_grep.sgconfig import read_rule_documents
from rulepack.adapters.engine.ast_grep.yaml import dump_yaml, dump_yaml_all
from rulepack.core.errors import ConfigError


def test_sgconfig_imports_when_pyyaml_has_no_libyaml() -> None:
    module = "rulepack.adapters.engine.ast_grep.yaml"
    script = f"import sys; sys.modules['yaml._yaml'] = None; import {module}"

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr


def test_ast_grep_reads_the_same_values_when_rulepack_rewrites_a_rule(
    tmp_path: Path,
) -> None:
    rule_path = tmp_path / "scalars.yml"
    scalars = (
        "1:30, 1:30.5, 012, -012, 007, 09, 0o17, -0o7, 0x1A, 0X1A, 0b11, 0O7, 0B1,"
        " +5, 1_000, 1__0, 1_0.5, 0_1, 1e3, 1E+3, 1.e3, .5, 1.50, .inf, .nan, inf,"
        " on, yes, True, tRue, ~, Null, =, <<, 2020-01-01,"
        " '012', '1e3', '0o17', '0X1A', '1_000', '1:30', 'true', '~', ''"
    )
    rule_path.write_text(
        "id: scalars\n"
        "language: python\n"
        "rule: {kind: integer}\n"
        "metadata:\n"
        "  base: &base {key: value}\n"
        "  merged: {<<: *base}\n"
        f"  scalars: [{scalars}]\n",
        encoding="utf-8",
    )
    target = tmp_path / "target.py"
    target.write_text("x = 1\n", encoding="utf-8")

    def read_metadata() -> str:
        completed = subprocess.run(
            [
                "ast-grep",
                "scan",
                f"--rule={rule_path}",
                "--include-metadata",
                "--json",
                str(target),
            ],
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        assert completed.stdout, completed.stderr
        [finding] = json.loads(completed.stdout)
        return json.dumps(finding["metadata"], sort_keys=True)

    original = read_metadata()

    document = next(read_rule_documents(rule_path))
    rule_path.write_text(dump_yaml(document.body), encoding="utf-8")

    assert read_metadata() == original


def test_reading_reports_the_path_when_the_loader_rejects_the_text_up_front(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pure Python loader checks the characters as it is built."""
    path = tmp_path / "rule.yml"
    path.write_text("id: sample\n", encoding="utf-8")
    monkeypatch.setattr(
        "rulepack.adapters.engine.ast_grep.yaml.AstGrepLoader",
        Mock(side_effect=yaml.YAMLError("unacceptable character")),
    )

    with pytest.raises(ConfigError) as error:
        next(read_rule_documents(path))

    assert str(error.value) == f"{path}: unacceptable character"


@pytest.mark.parametrize(
    "dump",
    [dump_yaml, lambda value: dump_yaml_all([value])],
    ids=["one-document", "documents"],
)
def test_dumping_fails_as_a_config_error_when_yaml_cannot_hold_the_value(
    dump: Callable[[object], str],
) -> None:
    with pytest.raises(ConfigError, match="cannot represent an object"):
        dump(object())
