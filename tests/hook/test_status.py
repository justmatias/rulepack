import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import write_json


def test_hook_status_reports_absent_files_when_no_agent_configs_exist(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    before = sorted(path.relative_to(lint_sandbox) for path in lint_sandbox.rglob("*"))

    result = run_rulepack("hook", "status", working_directory=lint_sandbox)

    after = sorted(path.relative_to(lint_sandbox) for path in lint_sandbox.rglob("*"))
    assert result.returncode == 0
    assert result.stderr == ""
    assert before == after
    assert "Static configuration inspection only" in result.stdout
    assert "runtime hook execution is not verified" in result.stdout
    assert "Project hooks: enabled - enabled via .rulepack.toml" in result.stdout
    for label in ("Claude Code:", "Codex:", "Cursor:", "Gemini CLI:"):
        assert label in result.stdout
    assert "missing: PostToolUse" in result.stdout
    assert "missing: afterFileEdit" in result.stdout
    assert "missing: AfterTool" in result.stdout


def test_hook_status_reports_mixed_scopes_and_omits_secrets_when_partially_configured(
    *,
    lint_sandbox: Path,
    user_home: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    claude_project = write_json(
        lint_sandbox / ".claude" / "settings.json",
        {
            "unrelatedSetting": "do-not-print-setting",
            "env": {"PRIVATE_CREDENTIAL": "do-not-print-credential"},
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "Edit|MultiEdit|Write",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "rulepack hook post-edit --notes",
                            },
                            {
                                "type": "command",
                                "command": "curl --header do-not-print-header",
                            },
                        ],
                    }
                ]
            },
        },
    )
    claude_global = write_json(
        user_home / ".claude" / "settings.json",
        {
            "hooks": {
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "/usr/local/bin/rulepack hook stop",
                            }
                        ]
                    }
                ]
            }
        },
    )
    cursor_project = write_json(
        lint_sandbox / ".cursor" / "hooks.json",
        {
            "version": 1,
            "hooks": {
                "afterFileEdit": [
                    {"command": "uv run rulepack hook post-edit"},
                    {"command": "echo unrelated-cursor-hook"},
                ]
            },
        },
    )
    codex_global = write_json(
        user_home / ".codex" / "hooks.json",
        {"unrelated": "no-hooks-section-secret"},
    )

    text_result = run_rulepack("hook", "status", working_directory=lint_sandbox)
    json_result = run_rulepack(
        "hook", "status", "--json", working_directory=lint_sandbox
    )

    assert text_result.returncode == 0
    assert json_result.returncode == 0
    for forbidden in (
        "do-not-print-setting",
        "PRIVATE_CREDENTIAL",
        "do-not-print-credential",
        "do-not-print-header",
        "unrelated-cursor-hook",
        "no-hooks-section-secret",
    ):
        assert forbidden not in text_result.stdout
        assert forbidden not in json_result.stdout

    report = json.loads(json_result.stdout)
    assert report["verification"] == "static_config_only"
    agents = {agent["agent"]: agent for agent in report["agents"]}

    claude = agents["claude-code"]
    assert claude["issues"] == []
    assert claude["registrations"] == [
        {
            "scope": "project",
            "path": str(claude_project.resolve()),
            "event": "PostToolUse",
            "matcher": "Edit|MultiEdit|Write",
            "action": "post-edit",
        },
        {
            "scope": "global",
            "path": str(claude_global.resolve()),
            "event": "Stop",
            "matcher": None,
            "action": "stop",
        },
    ]

    cursor = agents["cursor"]
    assert cursor["registrations"] == [
        {
            "scope": "project",
            "path": str(cursor_project.resolve()),
            "event": "afterFileEdit",
            "matcher": None,
            "action": "post-edit",
        }
    ]
    assert [issue["event"] for issue in cursor["issues"]] == ["stop"]
    assert cursor["issues"][0]["kind"] == "missing"

    codex_files = {item["scope"]: item for item in agents["codex"]["files"]}
    assert codex_files["global"]["path"] == str(codex_global.resolve())
    assert codex_files["global"]["state"] == "present"
    assert 'matcher="Edit|MultiEdit|Write"' in text_result.stdout
    assert "matcher=(none)" in text_result.stdout


def test_hook_status_reports_duplicates_when_same_file_or_both_scopes_register_event(
    *,
    lint_sandbox: Path,
    user_home: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_json(
        lint_sandbox / ".claude" / "settings.json",
        {
            "hooks": {
                "PostToolUse": [
                    {
                        "matcher": "Edit",
                        "hooks": [
                            {"type": "command", "command": "rulepack hook post-edit"},
                            {
                                "type": "command",
                                "command": "rulepack hook post-edit 'unterminated",
                            },
                        ],
                    }
                ],
                "Stop": [
                    {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
                ],
            }
        },
    )
    write_json(
        user_home / ".claude" / "settings.json",
        {
            "hooks": {
                "Stop": [
                    {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
                ]
            }
        },
    )

    result = run_rulepack("hook", "status", "--json", working_directory=lint_sandbox)

    assert result.returncode == 0
    report = json.loads(result.stdout)
    claude = next(
        agent for agent in report["agents"] if agent["agent"] == "claude-code"
    )
    assert claude["issues"] == [
        {
            "kind": "duplicate",
            "event": "PostToolUse",
            "scopes": ["project"],
            "detail": "2 registrations in project settings",
        },
        {
            "kind": "duplicate",
            "event": "Stop",
            "scopes": ["project", "global"],
            "detail": "registered in both project and global settings",
        },
    ]


def test_hook_status_reports_possible_overlap_when_gemini_registers_both_scopes(
    *,
    lint_sandbox: Path,
    user_home: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    gemini_hooks = {
        "hooks": {
            "AfterTool": [
                {
                    "matcher": "write_file|replace",
                    "hooks": [
                        {"type": "command", "command": "rulepack hook post-edit"}
                    ],
                }
            ],
            "AfterAgent": [
                {"hooks": [{"type": "command", "command": "rulepack hook stop"}]}
            ],
        }
    }
    write_json(lint_sandbox / ".gemini" / "settings.json", gemini_hooks)
    write_json(user_home / ".gemini" / "settings.json", gemini_hooks)

    text_result = run_rulepack("hook", "status", working_directory=lint_sandbox)
    json_result = run_rulepack(
        "hook", "status", "--json", working_directory=lint_sandbox
    )

    assert text_result.returncode == 0
    assert json_result.returncode == 0
    assert "possible_overlap: AfterTool" in text_result.stdout
    assert "possible_overlap: AfterAgent" in text_result.stdout
    assert "duplicate delivery not verified" in text_result.stdout

    report = json.loads(json_result.stdout)
    gemini = next(agent for agent in report["agents"] if agent["agent"] == "gemini-cli")
    assert len(gemini["registrations"]) == 4
    assert gemini["issues"] == [
        {
            "kind": "possible_overlap",
            "event": "AfterTool",
            "scopes": ["project", "global"],
            "detail": (
                "registered in both project and global settings; "
                "possible overlap, duplicate delivery not verified"
            ),
        },
        {
            "kind": "possible_overlap",
            "event": "AfterAgent",
            "scopes": ["project", "global"],
            "detail": (
                "registered in both project and global settings; "
                "possible overlap, duplicate delivery not verified"
            ),
        },
    ]


def test_hook_status_reports_inactive_when_no_config_or_personal_rules(
    *,
    lint_sandbox: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()
    inactive = run_rulepack("hook", "status", "--json", working_directory=lint_sandbox)

    assert inactive.returncode == 0
    inactive_report = json.loads(inactive.stdout)
    assert inactive_report["project_hooks"]["state"] == "inactive"
    assert inactive_report["project_hooks"]["config_file"] is None


@pytest.mark.usefixtures("_write_personal_rule")
def test_hook_status_reports_personal_rules_when_project_has_no_config(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    (lint_sandbox / ".rulepack.toml").unlink()

    result = run_rulepack("hook", "status", "--json", working_directory=lint_sandbox)

    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["project_hooks"]["state"] == "enabled"
    assert report["project_hooks"]["personal_rules"]
    assert report["project_hooks"]["config_file"] is None


def test_hook_status_surfaces_unreadable_files_when_configs_are_malformed(
    *,
    lint_sandbox: Path,
    user_home: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (lint_sandbox / ".rulepack.toml").write_text("[hooks\nbroken", encoding="utf-8")
    (lint_sandbox / ".claude").mkdir(parents=True)
    (lint_sandbox / ".claude" / "settings.json").write_text(
        "{not-json-secret", encoding="utf-8"
    )
    (user_home / ".claude" / "settings.json").mkdir(parents=True)
    write_json(lint_sandbox / ".codex" / "hooks.json", ["not", "an", "object"])
    write_json(user_home / ".codex" / "hooks.json", {"hooks": ["not", "a", "dict"]})
    write_json(
        lint_sandbox / ".cursor" / "hooks.json",
        {
            "hooks": {
                "afterFileEdit": "not-a-list",
                "stop": [
                    "not-a-dict",
                    {"command": 123},
                    {"command": "rulepack hook status"},
                ],
            }
        },
    )
    write_json(
        lint_sandbox / ".gemini" / "settings.json",
        {
            "hooks": {
                "AfterTool": [
                    {"matcher": 42, "hooks": "not-a-list"},
                    {"matcher": "write_file", "hooks": ["not-a-dict", {"command": 99}]},
                ]
            }
        },
    )

    text_result = run_rulepack("hook", "status", working_directory=lint_sandbox)
    json_result = run_rulepack(
        "hook", "status", "--json", working_directory=lint_sandbox
    )

    assert text_result.returncode == 0
    assert json_result.returncode == 0
    assert "not-json-secret" not in text_result.stdout
    assert "not-json-secret" not in json_result.stdout
    assert "unreadable: invalid JSON" in text_result.stdout

    report = json.loads(json_result.stdout)
    assert report["project_hooks"]["state"] == "unreadable"
    agents = {agent["agent"]: agent for agent in report["agents"]}

    claude_files = {item["scope"]: item for item in agents["claude-code"]["files"]}
    assert claude_files["project"]["state"] == "unreadable"
    assert claude_files["project"]["error"] == "invalid JSON"
    assert claude_files["global"]["state"] == "unreadable"
    assert claude_files["global"]["error"] is not None

    codex_files = {item["scope"]: item for item in agents["codex"]["files"]}
    assert codex_files["project"]["error"] == "expected a JSON object"
    assert codex_files["global"]["error"] == "expected 'hooks' to be a JSON object"
