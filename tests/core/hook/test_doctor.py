from collections.abc import Callable
from pathlib import Path

import pytest
from syrupy.assertion import SnapshotAssertion

from rulepack.adapters.harnesses.fake import FakeHookSettingsReader
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.errors import ConfigError
from rulepack.core.hook import diagnose_hooks
from rulepack.core.models.hook import DoctorCheck
from rulepack.core.ports import HookSetupDeps
from tests.helpers.pure import (
    ANTIGRAVITY_HOOKS,
    HookFileCase,
    make_claude_hooks,
    remove_hook_event,
)

from .helpers import PostEditUnderStopCase, render_checks


@pytest.mark.usefixtures("_write_stop_hook_settings")
def test_doctor_fails_a_registration_when_its_executable_is_not_available(
    *, project_root: Path, fake_home: Path, hook_setup_deps: HookSetupDeps
) -> None:
    checks = diagnose_hooks(
        directory=project_root, home=fake_home, deps=hook_setup_deps
    )

    [check] = [
        check for check in checks if check.subject.endswith("settings.json Stop")
    ]
    assert check.status == "fail"
    assert "is not on this shell's PATH" in check.message


def test_doctor_passes_and_lists_manual_checks_when_setup_matches_docs(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    documented_hook_file: HookFileCase,
    report_snapshot: SnapshotAssertion,
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    assert documented_hook_file.manual_check.removeprefix("CHECK ") in report
    assert report == report_snapshot


def test_doctor_passes_when_antigravity_file_has_non_table_top_level_keys(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    project_root: Path,
    write_fake_hook_file: Callable[[Path, object], None],
    report_snapshot: SnapshotAssertion,
) -> None:
    write_fake_hook_file(
        project_root / ".agents" / "hooks.json",
        {"version": 1, **ANTIGRAVITY_HOOKS},
    )

    report = render_checks(diagnose())

    assert "fail " not in report
    assert report == report_snapshot


@pytest.mark.usefixtures("_write_project_and_user_hooks")
def test_doctor_asks_to_check_events_when_project_and_user_files_register_them(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    report_snapshot: SnapshotAssertion,
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    assert report == report_snapshot


@pytest.mark.usefixtures("_write_single_event_hooks")
def test_doctor_asks_to_check_when_only_one_event_is_registered(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    report_snapshot: SnapshotAssertion,
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    assert report == report_snapshot


def test_doctor_shows_commands_when_duplicates_in_one_file_differ(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook stop --min-severity hint"),
    )

    assert (
        "manual Claude Code: `rulepack hook stop` is registered more than once:"
        " .claude/settings.json PostToolUse (`rulepack hook stop --min-severity hint`),"
        " .claude/settings.json Stop (`rulepack hook stop`)."
    ) in render_checks(diagnose())


def test_doctor_counts_entries_when_their_places_read_the_same(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    stop = {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
    write_fake_hook_file(claude_settings_path, {"hooks": {"Stop": [stop, stop]}})

    assert (
        "`rulepack hook stop` is registered more than once:"
        " .claude/settings.json Stop 2 times."
    ) in render_checks(diagnose())


def test_doctor_counts_by_rulepack_event_when_stop_event_holds_both_commands(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    post_edit_under_stop: PostEditUnderStopCase,
) -> None:
    report = render_checks(diagnose())

    assert "fail " in report
    missing = "manual Claude Code: `rulepack hook post-edit` is not registered."
    assert (missing in report) is post_edit_under_stop.reported_missing


def test_doctor_reports_no_missing_event_when_a_hook_file_is_unreadable(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    fake_home: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_settings_path, "{not json")
    write_fake_hook_file(
        fake_home / ".claude" / "settings.json",
        remove_hook_event(make_claude_hooks(), "PostToolUse"),
    )

    report = render_checks(diagnose())

    assert "fail " in report
    assert "is not registered" not in report


def test_doctor_reports_no_missing_event_when_only_unknown_events_are_registered(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(
        claude_settings_path,
        remove_hook_event(
            make_claude_hooks(post_edit="rulepack hook postedit"), "Stop"
        ),
    )

    report = render_checks(diagnose())

    assert "fail " in report
    assert "is not registered" not in report


def test_doctor_fails_with_fix_when_hook_is_broken(
    *, diagnose: Callable[[], list[DoctorCheck]], broken_hooks_failure: str
) -> None:
    assert broken_hooks_failure in render_checks(diagnose())


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_shows_tilde_path_when_user_hook_file_is_invalid(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    fake_home: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(fake_home / ".codex" / "hooks.json", "{not json")

    assert "fail Codex ~/.codex/hooks.json: Cannot read hooks:" in render_checks(
        diagnose()
    )


@pytest.mark.usefixtures("_write_blank_local_settings")
def test_doctor_has_no_failures_when_another_file_in_scope_is_blank(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    write_fake_hook_file(claude_settings_path, make_claude_hooks())

    assert "fail " not in render_checks(diagnose())


def test_doctor_fails_when_no_command_hook_runs_rulepack(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_fake_hook_file: Callable[[Path, object], None],
) -> None:
    handlers = [
        {"type": "command", "command": "other"},
        {"type": "prompt", "command": "rulepack hook stop"},
    ]
    write_fake_hook_file(
        claude_settings_path, {"hooks": {"Stop": [{"hooks": handlers}]}}
    )

    report = render_checks(diagnose())

    assert "fail hooks: No agent hook file registers `rulepack hook`." in report
    assert "manual " not in report


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_fails_when_project_has_no_config_or_personal_rules(
    diagnose: Callable[[], list[DoctorCheck]], fake_projects: FakeProjectStore
) -> None:
    fake_projects.configs.clear()

    assert "fail project: No .rulepack.toml or personal rules" in render_checks(
        diagnose()
    )


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_passes_project_when_only_personal_rules_exist(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    fake_home: Path,
    fake_projects: FakeProjectStore,
) -> None:
    fake_projects.configs.clear()
    rules = fake_home / ".config" / "rulepack" / "lint" / "rules"
    fake_projects.user_rules = rules

    report = render_checks(diagnose())

    assert "fail " not in report
    assert f"pass project: Hooks scan with {rules}." in report


@pytest.mark.usefixtures("_write_claude_hooks", "_use_project_outside_git")
def test_doctor_asks_to_check_stop_when_the_project_is_outside_git(
    diagnose: Callable[[], list[DoctorCheck]],
) -> None:
    report = render_checks(diagnose())

    assert "manual project: Not a Git repository, so stop does not scan." in report


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_says_nothing_about_git_when_the_project_is_in_a_repository(
    diagnose: Callable[[], list[DoctorCheck]],
) -> None:
    assert "Not a Git repository" not in render_checks(diagnose())


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_fails_when_project_config_is_invalid(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    project_root: Path,
    fake_projects: FakeProjectStore,
) -> None:
    fake_projects.configs[project_root] = ConfigError("hooks: unknown field")

    assert "fail project: " in render_checks(diagnose())


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_skips_directories_when_a_hook_settings_path_is_a_directory(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_local_settings_path: Path,
    fake_hook_reader: FakeHookSettingsReader,
) -> None:
    fake_hook_reader.files[claude_local_settings_path] = IsADirectoryError(
        str(claude_local_settings_path)
    )

    report = render_checks(diagnose())

    assert "fail " not in report
    assert "settings.local.json" not in report
