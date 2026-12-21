import io
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.hook.state import SESSION_LOCK_NAME
from tests.cli.helpers import write_user_rule
from tests.helpers import run_git

from .helpers import (
    CURSOR_EDIT,
    CURSOR_STOP,
    HarnessCase,
    read_cursor_context,
    read_cursor_followup,
    read_stderr_report,
)


@pytest.fixture(autouse=True)
def _isolate_temp_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate the stop hook's temp-directory marker from other tests."""
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


@pytest.fixture
def _write_conflicting_personal_rule(user_home: Path, lint_sandbox: Path) -> None:
    write_user_rule(
        user_home=user_home, lint_sandbox=lint_sandbox, rule_id="sample-error"
    )


@pytest.fixture(params=["post-edit", "stop"])
def hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _append_long_note_to_sample_warning(lint_sandbox: Path) -> None:
    """A 10 KB note with a newline, a tab, an escape and a bidi override in it."""
    rule = lint_sandbox / "lint" / "rules" / "sample-warning.yml"
    with rule.open("a", encoding="utf-8") as stream:
        stream.write('note: "Use\\n\\tlogging\\u001b\\u202e ' + "x" * 10_000 + '"\n')


@pytest.fixture
def _write_repeated_warning_target(lint_sandbox: Path) -> None:
    (lint_sandbox / "target.py").write_text("print(1); print(2)\n", encoding="utf-8")


@pytest.fixture(params=[True, False])
def _configure_project(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    if not request.param:
        (lint_sandbox / ".rulepack.toml").unlink()


@pytest.fixture
def run_hook(tmp_path: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        *,
        repository: Path,
        event: str,
        notes: bool = False,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        arguments = ["--notes"] if notes else []
        if min_severity is not None:
            arguments.extend(["--min-severity", min_severity])
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "hook", event, *arguments],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(repository), **payload}),
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def run_hook_with_short_budget(
    monkeypatch: pytest.MonkeyPatch,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run a hook in-process with HOOK_TIMEOUT short enough to expire immediately."""

    def run(
        *,
        repository: Path,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        monkeypatch.setattr("rulepack.hook.runner.HOOK_TIMEOUT", 0.000001)
        monkeypatch.setattr(
            sys,
            "stdin",
            io.StringIO(json.dumps({"cwd": str(repository), **payload})),
        )
        arguments = ["post-edit"]
        if min_severity is not None:
            arguments.extend(["--min-severity", min_severity])
        return run_rulepack("hook", *arguments)

    return run


@pytest.fixture
def run_post_edit(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        file_path: str = "target.py", *, notes: bool = False
    ) -> subprocess.CompletedProcess[str]:
        return run_hook(
            repository=lint_sandbox,
            event="post-edit",
            notes=notes,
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
def bare_except_source() -> str:
    return "try:\n    value = 1\nexcept:\n    raise\n"


@pytest.fixture
def violating_target(lint_sandbox: Path) -> Path:
    return lint_sandbox / "target.py"


@pytest.fixture
def _write_violating_target(violating_target: Path, bare_except_source: str) -> None:
    violating_target.write_text(bare_except_source, encoding="utf-8")


@pytest.fixture
def two_finding_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source + "print(1)\n", encoding="utf-8")
    return target


@pytest.fixture
def many_violating_files_patch(lint_sandbox: Path, bare_except_source: str) -> str:
    """A patch whose findings exceed the report budget."""
    names = [f"mod_{index:02d}.py" for index in range(12)]
    for name in names:
        (lint_sandbox / name).write_text(bare_except_source, encoding="utf-8")
    return "\n".join([
        "*** Begin Patch",
        *[f"*** Add File: {name}\n+pass" for name in names],
        "*** End Patch",
    ])


@pytest.fixture(params=["invalid/target.py", "target.txt"])
def unscanned_target(
    *, lint_sandbox: Path, bare_except_source: str, request: pytest.FixtureRequest
) -> Path:
    """A violating file that the sample config excludes or does not scan."""
    target = lint_sandbox / request.param
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def append_sandbox_config(lint_sandbox: Path) -> Callable[[str], None]:
    def append(content: str) -> None:
        with (lint_sandbox / ".rulepack.toml").open("a", encoding="utf-8") as stream:
            stream.write("\n" + content)

    return append


@pytest.fixture(params=["  *** Add File: target.py", "*** Add File: target.py  "])
def padded_add_header(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=[{"stop_hook_active": False}, {}])
def inactive_stop_flag(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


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
    _write_info_and_hint_rules: None,  # pylint: disable=unused-argument  # rules exist first
) -> None:
    (lint_sandbox / "target.py").write_text(
        bare_except_source + "print(1)\ninfo_call(1)\nhint_call(1)\n",
        encoding="utf-8",
    )


@pytest.fixture
def _write_low_severity_target(
    lint_sandbox: Path,
    _write_info_and_hint_rules: None,  # pylint: disable=unused-argument  # rules exist first
) -> None:
    (lint_sandbox / "target.py").write_text(
        "info_call(1)\nhint_call(1)\n", encoding="utf-8"
    )


@pytest.fixture
def _write_sample_eval_rule(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "rules" / "sample-eval.yml").write_text(
        "id: sample-eval\n"
        "language: Python\n"
        "severity: warning\n"
        "message: Avoid eval\n"
        "rule:\n"
        "  pattern: eval($$$)\n",
        encoding="utf-8",
    )


@pytest.fixture
def two_warning_target(lint_sandbox: Path) -> Path:
    return lint_sandbox / "target.py"


@pytest.fixture
def _write_two_warning_target(two_warning_target: Path) -> None:
    two_warning_target.write_text("print(1)\nprint(2)\n", encoding="utf-8")


@pytest.fixture
def _write_two_warning_files(lint_sandbox: Path) -> None:
    (lint_sandbox / "a.py").write_text("print(1)\n", encoding="utf-8")
    (lint_sandbox / "b.py").write_text("print(2)\n", encoding="utf-8")


@pytest.fixture
def run_session_post_edit(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        *, session_id: str, file_path: str = "target.py"
    ) -> subprocess.CompletedProcess[str]:
        return run_hook(
            repository=lint_sandbox,
            event="post-edit",
            min_severity="warning",
            session_id=session_id,
            tool_input={"file_path": file_path},
        )

    return run


@pytest.fixture
def run_two_project_patch(
    lint_sandbox: Path, run_hook: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    nested = lint_sandbox / "nested"
    nested.mkdir()
    (nested / "clean.py").write_text("value = 1\n", encoding="utf-8")

    def run_patch(*, failing: bool = False) -> subprocess.CompletedProcess[str]:
        content = "[scan]\nnot_a_setting = true\n" if failing else ""
        (nested / ".rulepack.toml").write_text(content, encoding="utf-8")

        return run_hook(
            repository=lint_sandbox,
            event="post-edit",
            notes=True,
            min_severity="warning",
            session_id="partial",
            tool_name="apply_patch",
            tool_input={
                "command": "*** Update File: target.py\n*** Update File: nested/clean.py\n"
            },
        )

    return run_patch


@pytest.fixture
def _block_session_lock(tmp_path: Path) -> None:
    (tmp_path / SESSION_LOCK_NAME).mkdir()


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
    _write_violating_target: None,  # pylint: disable=unused-argument  # file exists first
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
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
def _commit_preexisting_violation(
    *,
    violating_target: Path,
    _write_violating_target: None,  # pylint: disable=unused-argument  # file exists first
    commit: Callable[..., None],
) -> None:
    """Commit target.py with a bare `except:` on lines 3-4."""
    commit(violating_target.parent, "preexisting violation")


@pytest.fixture
def _append_new_violation(
    *,
    _commit_preexisting_violation: None,
    violating_target: Path,
    bare_except_source: str,
) -> None:
    """Add an uncommitted bare `except:` on lines 8-9, after the commit."""
    with violating_target.open("a", encoding="utf-8") as stream:
        stream.write("\n" + bare_except_source)


@pytest.fixture(params=["Edit", "replace"], ids=["claude-edit", "gemini-replace"])
def edit_payload(
    request: pytest.FixtureRequest, violating_target: Path
) -> dict[str, object]:
    return {
        "tool_name": request.param,
        "tool_input": {"file_path": str(violating_target)},
    }


@pytest.fixture
def _commit_on_earlier_branch(lint_sandbox: Path, commit: Callable[..., None]) -> None:
    """Commit earlier.py with a print call on a feature branch."""
    run_git(lint_sandbox, "checkout", "-b", "feature/earlier-work")
    (lint_sandbox / "earlier.py").write_text("print('old')\n", encoding="utf-8")
    commit(lint_sandbox, "earlier branch commit")


@pytest.fixture
def _write_uncommitted_print(lint_sandbox: Path) -> None:
    """Write current.py with a print call, as a shell edit would."""
    (lint_sandbox / "current.py").write_text("print('new')\n", encoding="utf-8")


@pytest.fixture
def _write_dirty_violation(lint_sandbox: Path, bare_except_source: str) -> None:
    """Leave an uncommitted bare `except:` in dirty.py from before the session."""
    (lint_sandbox / "dirty.py").write_text(bare_except_source, encoding="utf-8")
