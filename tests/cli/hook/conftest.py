import io
import json
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from rulepack.adapters.sessions import SqliteSessionStateStore
from tests.cli.helpers import RunCommand
from tests.helpers.pure import make_claude_hooks

from .helpers import (
    CURSOR_EDIT,
    CURSOR_STOP,
    HarnessCase,
    ThresholdCase,
    build_hook_arguments,
    read_cursor_context,
    read_cursor_followup,
    read_stderr_report,
)


@pytest.fixture
def _write_damaged_session_lock() -> None:
    directory = SqliteSessionStateStore.locate_state_directory()
    directory.mkdir(parents=True)
    (directory / SqliteSessionStateStore.LOCK_NAME).write_text(
        "not a database " * 100, encoding="utf-8"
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
    run_hook: RunCommand,
    antigravity_tool: str,
) -> subprocess.CompletedProcess[str]:
    root = violating_target.parent
    return run_hook(
        repository=root,
        event="post-edit",
        hookEventName="PostToolUse",
        conversationId="first",
        toolCall={"name": antigravity_tool, "args": {"Path": violating_target.name}},
        result="Saved",
    )


@pytest.fixture
def run_hook(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run_rulepack: RunCommand
) -> RunCommand:
    """Run a hook in-process, from a folder outside the repository."""

    def run(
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

    return run


@pytest.fixture
def run_hook_process(tmp_path: Path) -> RunCommand:
    """Run a hook in its own process, for behavior that needs one."""

    def run(
        *,
        repository: Path,
        event: str,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        arguments = build_hook_arguments(event=event, min_severity=min_severity)
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "hook", *arguments],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(repository), **payload}),
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def run_post_edit(lint_sandbox: Path, run_hook: RunCommand) -> RunCommand:
    def run(file_path: str = "target.py") -> subprocess.CompletedProcess[str]:
        return run_hook(
            repository=lint_sandbox,
            event="post-edit",
            tool_input={"file_path": file_path},
        )

    return run


@pytest.fixture
def _enable_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_TIMING_ENABLED", "true")


@pytest.fixture
def _unset_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RULEPACK_TIMING_ENABLED", raising=False)


@pytest.fixture
def append_sandbox_config(lint_sandbox: Path) -> Callable[[str], None]:
    def append(content: str) -> None:
        with (lint_sandbox / ".rulepack.toml").open("a", encoding="utf-8") as stream:
            stream.write("\n" + content)

    return append


@pytest.fixture(params=["post-edit", "stop"])
def hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=[True, False])
def _configure_project(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    if not request.param:
        (lint_sandbox / ".rulepack.toml").unlink()


@pytest.fixture
def _write_info_and_hint_rules(lint_sandbox: Path) -> None:
    rules_dir = lint_sandbox / "lint" / "rules"
    (rules_dir / "sample-info.yml").write_text(
        "id: sample-info\n"
        "language: Python\n"
        "severity: info\n"
        "message: Sample info check\n"
        "note: Info note\n"
        "rule:\n"
        "  pattern: info_call($ARG)\n",
        encoding="utf-8",
    )
    (rules_dir / "sample-hint.yml").write_text(
        "id: sample-hint\n"
        "language: Python\n"
        "severity: hint\n"
        "message: Sample hint check\n"
        "note: Hint note\n"
        "rule:\n"
        "  pattern: hint_call($ARG)\n",
        encoding="utf-8",
    )


@pytest.fixture
def _write_all_severity_target(
    *,
    lint_sandbox: Path,
    bare_except_source: str,
    _write_info_and_hint_rules: None,
) -> None:
    (lint_sandbox / "target.py").write_text(
        bare_except_source + "print(1)\ninfo_call(1)\nhint_call(1)\n",
        encoding="utf-8",
    )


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
    """A hook event, its --min-severity and the severities it reports."""
    case: ThresholdCase = request.param
    return case


@pytest.fixture
def _install_fake_rulepack(tool_directory: Path, _patch_tool_directories: None) -> None:
    """Put an empty `rulepack` on PATH; doctor must resolve it without running it."""
    for name in ("rulepack", "rulepack.exe"):
        (tool_directory / name).touch(mode=0o755)


@pytest.fixture
def _write_empty_config(write_config: Callable[..., Path]) -> None:
    write_config("")


@pytest.fixture
def run_doctor(
    *, run_rulepack: RunCommand, git_repository: Path
) -> Callable[[], subprocess.CompletedProcess[str]]:
    return partial(run_rulepack, "hook", "doctor", working_directory=git_repository)


@pytest.fixture
def claude_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.json"


@pytest.fixture
def claude_local_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.local.json"


@pytest.fixture
def _write_claude_hooks(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks())


@pytest.fixture
def _write_local_hooks(
    claude_local_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_local_settings_path, make_claude_hooks())


@pytest.fixture
def _write_empty_settings(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, {})


@pytest.fixture
def _write_non_ascii_hook(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook post-edit 日本"),
    )


@pytest.fixture
def run_install_claude(*, git_repository: Path, run_rulepack: RunCommand) -> RunCommand:
    return partial(
        run_rulepack,
        "hook",
        "install",
        "--harness",
        "claude",
        working_directory=git_repository,
    )


@pytest.fixture
def run_uninstall_claude(
    *, git_repository: Path, run_rulepack: RunCommand
) -> RunCommand:
    return partial(
        run_rulepack,
        "hook",
        "uninstall",
        "--harness",
        "claude",
        working_directory=git_repository,
    )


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
def _write_broken_claude_settings(claude_settings_path: Path) -> None:
    claude_settings_path.parent.mkdir(parents=True)
    claude_settings_path.write_bytes(b"{not json")


@pytest.fixture
def _write_narrow_matcher_hook(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks(matcher="Write"))


@pytest.fixture
def populated_settings_text(claude_settings_path: Path) -> str:
    """Write Claude Code settings without rulepack; return the text written."""
    text = '{\n    "model": "opus",\n    "env": {}\n}\n'
    claude_settings_path.parent.mkdir(parents=True)
    claude_settings_path.write_bytes(text.encode())
    return text


@pytest.fixture
def _write_two_warning_files(lint_sandbox: Path) -> None:
    (lint_sandbox / "a.py").write_text("print(1)\n", encoding="utf-8")
    (lint_sandbox / "b.py").write_text("print(2)\n", encoding="utf-8")
