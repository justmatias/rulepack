import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from rulepack.config import resolve_config
from rulepack.core.ports import SourceVcs
from rulepack.rules import describe_rules


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_config_resolves_pack_selection_once_when_project_replaces_pack_rule(
    *, locked_consumer: Path, caplog: pytest.LogCaptureFixture, source_vcs: SourceVcs
) -> None:
    local_rule = (locked_consumer / "lint" / "rules" / "local.yml").resolve()
    lock_file = (locked_consumer / "rulepack.lock").resolve()

    with (
        caplog.at_level(logging.INFO),
        patch.object(
            Path, "read_text", autospec=True, side_effect=Path.read_text
        ) as read,
    ):
        rules = describe_rules(
            resolve_config(start=locked_consumer), sources=source_vcs
        )

    assert [(rule.id, rule.origin, rule.severity, rule.reason) for rule in rules] == [
        ("sample-error", "lint/rules/local.yml", "error", None),
        ("sample-error", "team/python-core", None, "replaced by a project rule"),
    ]
    read_paths = [Path(call.args[0]).resolve() for call in read.call_args_list]
    assert read_paths.count(local_rule) == 1
    assert read_paths.count(lock_file) == 1
    assert "replaces the pack check" not in caplog.text


@pytest.mark.usefixtures("_write_local_check_outside_repository")
def test_describe_rules_keeps_native_origin_when_rule_is_outside_repository(
    *, locked_consumer: Path, outside_rule: Path, source_vcs: SourceVcs
) -> None:
    rules = describe_rules(resolve_config(start=locked_consumer), sources=source_vcs)

    assert str(outside_rule) in [rule.origin for rule in rules]
