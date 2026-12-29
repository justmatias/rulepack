from copy import deepcopy
from pathlib import Path

import pytest

from rulepack.core.hook import plan_install
from rulepack.core.hook.changes import remove_hooks, render_settings
from rulepack.core.hook.hook_files import list_registrations
from rulepack.core.models.hook import (
    ANTIGRAVITY_SETUP,
    CLAUDE_SETUP,
    SettingsPlan,
)
from rulepack.core.ports import HookSetupPorts

from .helpers import LayoutCase


def test_render_keeps_the_old_layout_when_rewriting(layout_case: LayoutCase) -> None:
    rendered = render_settings(document={"a": "\u00e9"}, like=layout_case.like)

    assert rendered == layout_case.rendered


def test_remove_hooks_drops_the_hook_set_when_removal_empties_it() -> None:
    handler = {"type": "command", "command": "rulepack hook stop"}
    document: dict[str, object] = {
        "empty": {},
        "rulepack": {"Stop": [handler]},
        "format": {"Stop": [{"command": "fmt"}, handler]},
    }

    stripped = remove_hooks(harness=ANTIGRAVITY_SETUP, document=document)

    assert stripped == {"empty": {}, "format": {"Stop": [{"command": "fmt"}]}}
    assert list(document) == ["empty", "rulepack", "format"]


def test_remove_hooks_preserves_metadata_when_named_set_file_has_non_table_keys() -> (
    None
):
    document: dict[str, object] = {
        "version": 1,
        "rulepack": {"Stop": [{"type": "command", "command": "rulepack hook stop"}]},
    }

    stripped = remove_hooks(harness=ANTIGRAVITY_SETUP, document=document)

    assert stripped == {"version": 1}
    assert list(document) == ["version", "rulepack"]


def test_remove_hooks_ignores_the_group_command_when_an_entry_has_nested_hooks() -> (
    None
):
    command = "rulepack hook stop"
    entries: list[object] = [
        {"command": command, "hooks": [{"command": "fmt"}]},
        {"command": "fmt", "hooks": [{"command": command}]},
        {"command": command, "hooks": None},
    ]
    document: dict[str, object] = {"hooks": {"Stop": entries}}
    original = deepcopy(document)
    registrations = list_registrations(harness=CLAUDE_SETUP, document=document)
    assert [registration.command for registration in registrations] == [command] * 2

    stripped = remove_hooks(harness=CLAUDE_SETUP, document=document)

    assert stripped == {"hooks": {"Stop": entries[:1]}}
    assert document == original


@pytest.mark.usefixtures("_write_stop_hook_settings")
def test_install_adds_only_the_missing_event_when_one_hook_is_registered(
    tmp_path: Path, hook_setup_ports: HookSetupPorts
) -> None:
    plan = plan_install(
        harness=CLAUDE_SETUP,
        user_scope=False,
        directory=tmp_path,
        home=tmp_path / "home",
        ports=hook_setup_ports,
    )

    assert isinstance(plan, SettingsPlan)
    assert [change.commands for change in plan.changes] == [
        ["`rulepack hook post-edit`"]
    ]
