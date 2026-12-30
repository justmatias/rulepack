import json
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

import pytest

from rulepack.adapters.harnesses.fake import FakeHookSettingsReader
from rulepack.core.hook import plan_install
from rulepack.core.hook.changes import remove_hooks, render_settings
from rulepack.core.hook.hook_files import list_registrations
from rulepack.core.models.hook import (
    ANTIGRAVITY_SETUP,
    CLAUDE_SETUP,
    BlockedPlan,
    HarnessSetup,
    SettingsPlan,
)
from rulepack.core.ports import HookSetupDeps
from tests.helpers.pure import make_claude_hooks

from .helpers import FileState, LayoutCase, OtherScope, RemovalCase, render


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
    *, project_root: Path, fake_home: Path, hook_setup_deps: HookSetupDeps
) -> None:
    plan = plan_install(
        harness=CLAUDE_SETUP,
        user_scope=False,
        directory=project_root,
        home=fake_home,
        deps=hook_setup_deps,
    )

    assert isinstance(plan, SettingsPlan)
    assert [change.commands for change in plan.changes] == [
        ["`rulepack hook post-edit`"]
    ]


# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_install_writes_only_missing_hooks_when_planned_twice(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    harness_setup: HarnessSetup,
    user_scope: bool,
    settings_path: Path,
    file_state: FileState,
    fake_hook_reader: FakeHookSettingsReader,
) -> None:
    first = plan_for_install(harness=harness_setup, user_scope=user_scope)

    assert isinstance(first, SettingsPlan)
    expected = [] if file_state.before == file_state.after else [file_state.after]
    assert [change.after for change in first.changes] == expected
    for change in first.changes:
        assert change.path == settings_path
        assert change.before == (file_state.before or "")
        fake_hook_reader.files[change.path] = change.after.encode("utf-8")
    second = plan_for_install(harness=harness_setup, user_scope=user_scope)
    assert isinstance(second, SettingsPlan)
    assert second.changes == []


# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_uninstall_restores_the_file_when_planned_after_install(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    harness_setup: HarnessSetup,
    user_scope: bool,
    populated_text: str,
    fake_hook_reader: FakeHookSettingsReader,
) -> None:
    installed = plan_for_install(harness=harness_setup, user_scope=user_scope)
    assert isinstance(installed, SettingsPlan)
    [change] = installed.changes
    assert change.after != populated_text
    fake_hook_reader.files[change.path] = change.after.encode("utf-8")

    removal = plan_for_uninstall(harness=harness_setup, user_scope=user_scope)

    assert isinstance(removal, SettingsPlan)
    assert [change.after for change in removal.changes] == [populated_text]


def test_uninstall_changes_nothing_when_there_is_no_settings_file(
    *,
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    harness_setup: HarnessSetup,
) -> None:
    plan = plan_for_uninstall(harness=harness_setup)

    assert isinstance(plan, SettingsPlan)
    assert plan.changes == []


def test_install_keeps_a_hook_when_it_is_registered_elsewhere_in_scope(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    claude_local_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    handler = {"type": "command", "command": "rulepack hook post-edit"}
    write_fake_hook_file(
        claude_local_settings_path, {"hooks": {"Stop": [{"hooks": [handler]}]}}
    )

    plan = plan_for_install()

    assert isinstance(plan, SettingsPlan)
    [note] = plan.notes
    assert note.startswith(
        "`rulepack hook post-edit` is already registered in"
        " .claude/settings.local.json under Stop."
    )
    assert [change.commands for change in plan.changes] == [["`rulepack hook stop`"]]


def test_plans_warn_when_the_other_scope_registers_the_event(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    other_scope: OtherScope,
) -> None:
    install = plan_for_install(user_scope=other_scope.changed_user_scope)
    uninstall = plan_for_uninstall(user_scope=other_scope.changed_user_scope)

    where = f"registered in {other_scope.shown} under Stop"
    assert any(
        f"`rulepack hook stop` is also {where}" in warning
        for warning in install.warnings
    )
    assert any(
        f"`rulepack hook stop` is still {where}" in warning
        for warning in uninstall.warnings
    )


@pytest.mark.usefixtures("_write_broken_local_settings")
def test_plans_warn_when_the_other_scope_cannot_be_read(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
) -> None:
    plans = [plan_for_install(user_scope=True), plan_for_uninstall(user_scope=True)]

    for plan in plans:
        assert isinstance(plan, SettingsPlan)
        assert "Cannot read .claude/settings.local.json" in plan.warnings[0]


def test_plans_do_not_warn_when_the_project_is_the_home_directory(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    project_root: Path,
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_settings_path, make_claude_hooks())

    install = plan_for_install(user_scope=True, home=project_root)
    uninstall = plan_for_uninstall(user_scope=True, home=project_root)

    assert (install.warnings, uninstall.warnings) == ([], [])
    assert isinstance(install, SettingsPlan)
    assert install.changes == []


@pytest.mark.usefixtures("_write_broken_settings")
def test_plans_are_blocked_when_the_settings_file_is_broken(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
) -> None:
    install = plan_for_install()
    uninstall = plan_for_uninstall()

    assert isinstance(install, BlockedPlan)
    assert isinstance(uninstall, BlockedPlan)
    assert "Cannot read .claude/settings.json" in install.error
    assert "Cannot read .claude/settings.json" in uninstall.error
    assert json.loads(install.manual_entry)["hooks"].keys() == {"PostToolUse", "Stop"}


@pytest.mark.usefixtures("_write_claude_hooks", "_write_broken_local_settings")
def test_plans_are_blocked_when_another_file_in_scope_is_broken(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
) -> None:
    install = plan_for_install()
    uninstall = plan_for_uninstall()

    assert isinstance(install, BlockedPlan)
    assert isinstance(uninstall, BlockedPlan)
    assert "Cannot read .claude/settings.local.json" in install.error
    assert "Cannot read .claude/settings.local.json" in uninstall.error
    assert install.manual_entry == ""


def test_install_adds_the_event_when_only_an_unknown_one_is_registered(
    *,
    plan_for_install: Callable[..., SettingsPlan | BlockedPlan],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(
        claude_settings_path, make_claude_hooks(post_edit="rulepack hook postedit")
    )

    plan = plan_for_install()

    assert isinstance(plan, SettingsPlan)
    [change] = plan.changes
    assert "rulepack hook postedit" in change.after
    assert "rulepack hook post-edit" in change.after


def test_uninstall_removes_only_rulepack_hooks_when_others_share_the_file(
    *,
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    removal_case: RemovalCase,
) -> None:
    plan = plan_for_uninstall()

    assert isinstance(plan, SettingsPlan)
    [change] = plan.changes
    assert change.before == render(removal_case.before)
    assert change.after == render(removal_case.after)


def test_uninstall_keeps_the_command_when_it_is_chained(
    *,
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    document = make_claude_hooks(post_edit="format && rulepack hook post-edit")
    write_fake_hook_file(claude_settings_path, document)

    plan = plan_for_uninstall()

    assert isinstance(plan, SettingsPlan)
    [note] = plan.notes
    assert note.startswith(
        "`format && rulepack hook post-edit` in .claude/settings.json under PostToolUse"
    )
    [change] = plan.changes
    assert json.loads(change.after)["hooks"].keys() == {"PostToolUse"}


@pytest.mark.usefixtures("_write_claude_hooks")
def test_uninstall_cleans_both_files_when_claude_project_has_local_settings(
    *,
    plan_for_uninstall: Callable[..., SettingsPlan | BlockedPlan],
    claude_local_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_local_settings_path, make_claude_hooks())

    plan = plan_for_uninstall()

    assert isinstance(plan, SettingsPlan)
    assert [change.location for change in plan.changes] == [
        ".claude/settings.json",
        ".claude/settings.local.json",
    ]
    assert [json.loads(change.after) for change in plan.changes] == [{}, {}]
