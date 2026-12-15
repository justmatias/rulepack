import subprocess
from collections.abc import Callable
from pathlib import Path

from .helpers import read_json, write_json

GEMINI_MIXED_CONFIG = {
    "theme": "Default",
    "hooks": {
        "AfterTool": [
            {
                "matcher": "write_file|replace",
                "hooks": [
                    {"type": "command", "command": "rulepack hook post-edit"},
                    {"type": "command", "command": "prettier --write"},
                ],
            },
            {
                "matcher": "run_shell_command",
                "hooks": [{"type": "command", "command": "audit-shell"}],
            },
        ],
        "AfterAgent": [
            {
                "hooks": [
                    {"type": "command", "command": "rulepack hook stop --notes"},
                ]
            }
        ],
        "BeforeTool": [
            {
                "matcher": "*",
                "hooks": [{"type": "command", "command": "guard-tools"}],
            }
        ],
    },
}

GEMINI_EXPECTED_AFTER_UNINSTALL = {
    "theme": "Default",
    "hooks": {
        "AfterTool": [
            {
                "matcher": "write_file|replace",
                "hooks": [{"type": "command", "command": "prettier --write"}],
            },
            {
                "matcher": "run_shell_command",
                "hooks": [{"type": "command", "command": "audit-shell"}],
            },
        ],
        "BeforeTool": [
            {
                "matcher": "*",
                "hooks": [{"type": "command", "command": "guard-tools"}],
            }
        ],
    },
}


def test_uninstall_removes_codex_entries_and_preserves_siblings_when_config_is_populated(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config_path = write_json(
        git_repository / ".codex" / "hooks.json",
        {
            "customSetting": True,
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "apply_patch",
                        "hooks": [
                            {"type": "command", "command": "rulepack hook post-edit"},
                            {
                                "type": "command",
                                "command": "rulepack hook post-edit && echo done",
                            },
                            {"type": "prompt", "prompt": "Check style"},
                            {"type": "command"},
                            {"type": "command", "command": "rulepack lint"},
                            {"type": "command", "command": 'echo "unterminated'},
                        ],
                    },
                    {"matcher": "other_group_without_hooks"},
                ],
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": (
                                    r'"C:\Program Files\Rulepack\rulepack.exe" '
                                    "hook stop"
                                ),
                            }
                        ]
                    }
                ],
            },
        },
    )
    nested_dir = git_repository / "packages" / "app"
    nested_dir.mkdir(parents=True)

    result = run_rulepack(
        "hook", "uninstall", "--agent", "codex", working_directory=nested_dir
    )

    assert result.returncode == 0
    assert "Removed 2 rulepack hook entries from " in result.stdout
    assert "PostToolUse: rulepack hook post-edit" in result.stdout
    assert r'Stop: "C:\Program Files\Rulepack\rulepack.exe" hook stop' in result.stdout
    assert read_json(config_path) == {
        "customSetting": True,
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "apply_patch",
                    "hooks": [
                        {
                            "type": "command",
                            "command": "rulepack hook post-edit && echo done",
                        },
                        {"type": "prompt", "prompt": "Check style"},
                        {"type": "command"},
                        {"type": "command", "command": "rulepack lint"},
                        {"type": "command", "command": 'echo "unterminated'},
                    ],
                },
                {"matcher": "other_group_without_hooks"},
            ]
        },
    }


def test_uninstall_removes_hooks_key_when_only_rulepack_entries_exist_in_claude_code(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config_path = write_json(
        git_repository / ".claude" / "settings.json",
        {
            "permissions": {"allow": ["Read"]},
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "Edit|MultiEdit|Write",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "/usr/local/bin/rulepack hook post-edit",
                            }
                        ],
                    }
                ]
            },
        },
    )

    first = run_rulepack(
        "hook", "uninstall", "--agent", "claude-code", working_directory=git_repository
    )
    second = run_rulepack(
        "hook", "uninstall", "--agent", "claude-code", working_directory=git_repository
    )

    assert first.returncode == 0
    assert "Removed 1 rulepack hook entry from .claude/settings.json:" in first.stdout
    assert read_json(config_path) == {"permissions": {"allow": ["Read"]}}
    assert second.returncode == 0
    assert second.stdout == "No rulepack hook entries found in .claude/settings.json.\n"


def test_uninstall_removes_cursor_entries_and_preserves_version_when_config_is_populated(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config_path = write_json(
        git_repository / ".cursor" / "hooks.json",
        {
            "version": 1,
            "hooks": {
                "afterFileEdit": [
                    {"command": "rulepack hook post-edit"},
                    {"command": "prettier --write"},
                ],
                "stop": [{"command": "rulepack hook stop"}],
            },
        },
    )

    result = run_rulepack(
        "hook", "uninstall", "--agent", "cursor", working_directory=git_repository
    )

    assert result.returncode == 0
    assert "Removed 2 rulepack hook entries from .cursor/hooks.json:" in result.stdout
    assert read_json(config_path) == {
        "version": 1,
        "hooks": {"afterFileEdit": [{"command": "prettier --write"}]},
    }


def test_uninstall_previews_without_writing_when_dry_run_is_passed(
    git_repository: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config_path = write_json(
        git_repository / ".codex" / "hooks.json",
        {
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "apply_patch",
                        "hooks": [
                            {"type": "command", "command": "rulepack hook post-edit"}
                        ],
                    }
                ]
            }
        },
    )
    before = config_path.read_text(encoding="utf-8")

    result = run_rulepack(
        "hook",
        "uninstall",
        "--agent",
        "codex",
        "--dry-run",
        working_directory=git_repository,
    )

    assert result.returncode == 0
    assert "Would remove 1 rulepack hook entry from .codex/hooks.json:" in result.stdout
    assert config_path.read_text(encoding="utf-8") == before


def test_uninstall_succeeds_as_noop_when_config_file_or_entries_are_missing(
    tmp_path: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    missing = run_rulepack(
        "hook", "uninstall", "--agent", "codex", working_directory=tmp_path
    )
    assert missing.returncode == 0
    assert missing.stdout == "No rulepack hook entries found in .codex/hooks.json.\n"
    assert not (tmp_path / ".codex").exists()

    config_path = write_json(
        tmp_path / ".codex" / "hooks.json",
        {
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "apply_patch",
                        "hooks": [{"type": "command", "command": "ruff check ."}],
                    }
                ]
            }
        },
    )
    before = config_path.read_text(encoding="utf-8")
    unrelated = run_rulepack(
        "hook", "uninstall", "--agent", "codex", working_directory=tmp_path
    )
    assert unrelated.returncode == 0
    assert unrelated.stdout == "No rulepack hook entries found in .codex/hooks.json.\n"
    assert config_path.read_text(encoding="utf-8") == before


def test_uninstall_isolates_project_and_global_scopes_when_both_are_populated(
    *,
    git_repository: Path,
    user_home: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    project_path = write_json(
        git_repository / ".gemini" / "settings.json", GEMINI_MIXED_CONFIG
    )
    global_path = write_json(
        user_home / ".gemini" / "settings.json", GEMINI_MIXED_CONFIG
    )

    project_result = run_rulepack(
        "hook", "uninstall", "--agent", "gemini", working_directory=git_repository
    )

    assert project_result.returncode == 0
    assert (
        "Removed 2 rulepack hook entries from .gemini/settings.json:"
        in project_result.stdout
    )
    assert read_json(project_path) == GEMINI_EXPECTED_AFTER_UNINSTALL
    assert read_json(global_path) == GEMINI_MIXED_CONFIG

    global_result = run_rulepack(
        "hook",
        "uninstall",
        "--agent",
        "gemini",
        "--global",
        working_directory=git_repository,
    )

    assert global_result.returncode == 0
    assert (
        f"Removed 2 rulepack hook entries from {global_path}:" in global_result.stdout
    )
    assert read_json(global_path) == GEMINI_EXPECTED_AFTER_UNINSTALL

    repeat_global = run_rulepack(
        "hook",
        "uninstall",
        "--agent",
        "gemini",
        "--global",
        working_directory=git_repository,
    )
    assert repeat_global.returncode == 0
    assert repeat_global.stdout == f"No rulepack hook entries found in {global_path}.\n"


def test_uninstall_leaves_file_untouched_when_config_is_invalid_or_ambiguous(
    *,
    git_repository: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    invalid_hook_config_case: tuple[str, tuple[str, ...], str, str],
) -> None:
    agent, relative_parts, raw_text, expected_error = invalid_hook_config_case
    config_path = git_repository.joinpath(*relative_parts)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(raw_text, encoding="utf-8")

    result = run_rulepack(
        "hook", "uninstall", "--agent", agent, working_directory=git_repository
    )

    assert result.returncode == 2
    assert expected_error in result.stderr
    assert config_path.read_text(encoding="utf-8") == raw_text
