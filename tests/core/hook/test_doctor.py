from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.hook import diagnose_hooks
from rulepack.core.models.hook import DoctorCheck
from rulepack.core.ports import HookSetupPorts
from tests.helpers.integration import write_user_rule
from tests.helpers.pure import (
    ANTIGRAVITY_HOOKS,
    HookFileCase,
    make_claude_hooks,
    remove_hook_event,
)

from .helpers import CoverageCase, PostEditUnderStopCase, render_checks


@pytest.mark.usefixtures("_write_stop_hook_settings")
def test_doctor_fails_a_registration_when_its_executable_is_not_available(
    tmp_path: Path, hook_setup_ports: HookSetupPorts
) -> None:
    checks = diagnose_hooks(
        directory=tmp_path, home=tmp_path / "home", ports=hook_setup_ports
    )

    [check] = [
        check for check in checks if check.subject.endswith("settings.json Stop")
    ]
    assert check.status == "fail"
    assert "is not on this shell's PATH" in check.message


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_passes_and_lists_manual_checks_when_setup_matches_docs(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    documented_hook_file: HookFileCase,
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    assert "rulepack hook post-edit`" in report
    assert "rulepack hook stop`" in report
    assert documented_hook_file.manual_check.removeprefix("CHECK ") in report
    assert "manual delivery: Static checks cannot prove" in report
    assert report.count("manual ") == 2


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_passes_when_antigravity_file_has_non_table_top_level_keys(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    git_repository: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(
        git_repository / ".agents" / "hooks.json",
        {"version": 1, **ANTIGRAVITY_HOOKS},
    )

    report = render_checks(diagnose())

    assert "fail " not in report
    assert "pass Antigravity .agents/hooks.json PostToolUse:" in report
    assert "pass Antigravity .agents/hooks.json Stop:" in report


@pytest.mark.usefixtures("_write_empty_config", "_write_project_and_user_hooks")
def test_doctor_asks_to_check_events_when_project_and_user_files_register_them(
    *, diagnose: Callable[[], list[DoctorCheck]], coverage_case: CoverageCase
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    for event, harness_event in (
        ("post-edit", coverage_case.post_edit_event),
        ("stop", coverage_case.stop_event),
    ):
        assert (
            f"manual {coverage_case.harness}: `rulepack hook {event}` is registered"
            f" more than once: {coverage_case.project_path}"
            f" {coverage_case.hook_set}{harness_event}, ~/{coverage_case.user_path}"
            f" {coverage_case.hook_set}{harness_event}."
        ) in report
    assert report.count("manual ") == 4


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_asks_to_check_when_only_one_event_is_registered(
    *, diagnose: Callable[[], list[DoctorCheck]], missing_event_line: str
) -> None:
    report = render_checks(diagnose())

    assert "fail " not in report
    assert missing_event_line in report
    assert report.count("manual ") == 3


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_shows_commands_when_duplicates_in_one_file_differ(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook stop --min-severity hint"),
    )

    assert (
        "manual Claude Code: `rulepack hook stop` is registered more than once:"
        " .claude/settings.json PostToolUse (`rulepack hook stop --min-severity hint`),"
        " .claude/settings.json Stop (`rulepack hook stop`)."
    ) in render_checks(diagnose())


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_counts_entries_when_their_places_read_the_same(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    stop = {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
    write_hook_file(claude_settings_path, {"hooks": {"Stop": [stop, stop]}})

    assert (
        "`rulepack hook stop` is registered more than once:"
        " .claude/settings.json Stop 2 times."
    ) in render_checks(diagnose())


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_counts_by_rulepack_event_when_stop_event_holds_both_commands(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    post_edit_under_stop: PostEditUnderStopCase,
) -> None:
    report = render_checks(diagnose())

    assert "fail " in report
    missing = "manual Claude Code: `rulepack hook post-edit` is not registered."
    assert (missing in report) is post_edit_under_stop.reported_missing


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_reports_no_missing_event_when_a_hook_file_is_unreadable(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_settings_path, "{not json")
    write_hook_file(
        user_home / ".claude" / "settings.json",
        remove_hook_event(make_claude_hooks(), "PostToolUse"),
    )

    report = render_checks(diagnose())

    assert "fail " in report
    assert "is not registered" not in report


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_reports_no_missing_event_when_only_unknown_events_are_registered(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(
        claude_settings_path,
        remove_hook_event(
            make_claude_hooks(post_edit="rulepack hook postedit"), "Stop"
        ),
    )

    report = render_checks(diagnose())

    assert "fail " in report
    assert "is not registered" not in report


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_fails_with_fix_when_hook_is_broken(
    *, diagnose: Callable[[], list[DoctorCheck]], broken_hooks_failure: str
) -> None:
    assert broken_hooks_failure in render_checks(diagnose())


@pytest.mark.usefixtures("_write_empty_config", "_write_claude_hooks")
def test_doctor_shows_tilde_path_when_user_hook_file_is_invalid(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(user_home / ".codex" / "hooks.json", "{not json")

    assert "fail Codex ~/.codex/hooks.json: Cannot read hooks:" in render_checks(
        diagnose()
    )


@pytest.mark.usefixtures("_write_empty_config", "_write_blank_local_settings")
def test_doctor_has_no_failures_when_another_file_in_scope_is_blank(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks())

    assert "fail " not in render_checks(diagnose())


@pytest.mark.usefixtures("_write_empty_config")
def test_doctor_fails_when_no_command_hook_runs_rulepack(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    handlers = [
        {"type": "command", "command": "other"},
        {"type": "prompt", "command": "rulepack hook stop"},
    ]
    write_hook_file(claude_settings_path, {"hooks": {"Stop": [{"hooks": handlers}]}})

    report = render_checks(diagnose())

    assert "fail hooks: No agent hook file registers `rulepack hook`." in report
    assert "manual " not in report


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_fails_when_project_has_no_config_or_personal_rules(
    diagnose: Callable[[], list[DoctorCheck]],
) -> None:
    assert "fail project: No .rulepack.toml or personal rules" in render_checks(
        diagnose()
    )


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_passes_project_when_only_personal_rules_exist(
    *, diagnose: Callable[[], list[DoctorCheck]], user_home: Path
) -> None:
    write_user_rule(user_home=user_home, rule_id="personal-error")

    report = render_checks(diagnose())

    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    assert "fail " not in report
    assert f"pass project: Hooks scan with {rules}." in report


@pytest.mark.usefixtures("_write_claude_hooks")
def test_doctor_fails_when_project_config_is_invalid(
    *,
    diagnose: Callable[[], list[DoctorCheck]],
    write_config: Callable[..., Path],
) -> None:
    write_config("[hooks]\nunknown = 3\n")

    assert "fail project: " in render_checks(diagnose())
