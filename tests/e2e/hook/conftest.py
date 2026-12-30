import io
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.e2e.helpers import RunCommand
from tests.helpers.integration import run_command
from tests.helpers.pure import make_claude_hooks

from .helpers import (
    CURSOR_EDIT,
    CURSOR_STOP,
    HarnessCase,
    HookProject,
    ThresholdCase,
    build_hook_arguments,
    read_cursor_context,
    read_cursor_followup,
    read_stderr_report,
)


@pytest.fixture
def hook_project(
    *,
    lint_sandbox: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: RunCommand,
) -> HookProject:
    def invoke_hook(
        *,
        repository: Path,
        event: str,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        stdin = io.StringIO(json.dumps({"cwd": str(repository), **payload}))
        arguments = build_hook_arguments(event=event, min_severity=min_severity)
        with monkeypatch.context() as invocation:
            invocation.setattr(sys, "stdin", stdin)
            return run_rulepack("hook", *arguments, working_directory=tmp_path)

    def invoke_hook_process(
        *,
        repository: Path,
        event: str,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        arguments = build_hook_arguments(event=event, min_severity=min_severity)
        return run_command(
            command=[sys.executable, "-m", "rulepack", "hook", *arguments],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(repository), **payload}),
        )

    return HookProject(
        root=lint_sandbox,
        run_rulepack=run_rulepack,
        invoke_hook=invoke_hook,
        invoke_hook_process=invoke_hook_process,
    )


@pytest.fixture(
    params=[
        HarnessCase(
            edit={
                "hook_event_name": "PostToolUse",
                "tool_name": "Edit",
                "tool_input": {"file_path": "target.py"},
                "session_id": "claude",
            },
            stop={"hook_event_name": "Stop", "session_id": "claude"},
            retry={"stop_hook_active": True},
            read_edit_report=read_stderr_report,
            read_stop_report=read_stderr_report,
        ),
        HarnessCase(
            edit={
                "hook_event_name": "PostToolUse",
                "tool_name": "apply_patch",
                "tool_input": {
                    "command": "*** Begin Patch\n*** Update File: target.py\n*** End Patch"
                },
                "session_id": "codex",
            },
            stop={"hook_event_name": "Stop", "session_id": "codex"},
            retry={"stop_hook_active": True},
            read_edit_report=read_stderr_report,
            read_stop_report=read_stderr_report,
        ),
        HarnessCase(
            edit=CURSOR_EDIT,
            stop=CURSOR_STOP,
            retry={"loop_count": 1},
            read_edit_report=read_cursor_context,
            read_stop_report=read_cursor_followup,
        ),
    ],
    ids=["claude", "codex", "cursor"],
)
def harness_case(request: pytest.FixtureRequest) -> HarnessCase:
    return request.param


@pytest.fixture(params=["write_file", "edit_file"])
def antigravity_tool(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def antigravity_edit(
    *,
    violating_target: Path,
    _write_violating_target: None,
    hook_project: HookProject,
    antigravity_tool: str,
) -> subprocess.CompletedProcess[str]:
    return hook_project.hook(
        event="post-edit",
        hookEventName="PostToolUse",
        conversationId="first",
        toolCall={"name": antigravity_tool, "args": {"Path": violating_target.name}},
        result="Saved",
    )


@pytest.fixture
def _enable_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_TIMING_ENABLED", "true")


@pytest.fixture
def _unset_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RULEPACK_TIMING_ENABLED", raising=False)


@pytest.fixture
def _feed_undecodable_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(b"\xff"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", stdin)


@pytest.fixture
def _set_cp1252_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")


@pytest.fixture(params=["post-edit", "stop"])
def hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=[True, False])
def _configure_project(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    if not request.param:
        (lint_sandbox / ".rulepack.toml").unlink()


@pytest.fixture(
    params=[
        ThresholdCase(event="post-edit", severities={"error"}),
        ThresholdCase(event="stop", severities={"error", "warning"}),
        ThresholdCase(
            event="post-edit",
            min_severity="hint",
            severities={"error", "warning", "info", "hint"},
        ),
    ],
    ids=["post-edit", "stop", "min-severity-hint"],
)
def threshold_case(request: pytest.FixtureRequest) -> ThresholdCase:
    case: ThresholdCase = request.param
    return case


@pytest.fixture
def _install_fake_rulepack(tool_directory: Path, _patch_tool_directories: None) -> None:
    for name in ("rulepack", "rulepack.exe"):
        (tool_directory / name).touch(mode=0o755)


@pytest.fixture
def _write_empty_config(write_config: Callable[..., Path]) -> None:
    write_config("")


@pytest.fixture
def claude_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.json"


@pytest.fixture
def _write_claude_hooks(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks())


@pytest.fixture(
    params=[
        [],
        ["--harness", "vim"],
        ["--harness", "claude", "--harness", "codex"],
    ],
    ids=["missing", "unknown", "repeated"],
)
def harness_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def _write_broken_claude_settings(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, "{not json")


@pytest.fixture
def populated_settings_text(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> str:
    text = '{\n    "model": "opus",\n    "env": {}\n}\n'
    write_hook_file(claude_settings_path, text)
    return text
