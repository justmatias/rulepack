import io
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from rulepack.hook.state import SESSION_LOCK_NAME, locate_state_directory
from rulepack.packs import Lock
from rulepack.packs.sources import write_lock
from tests.cli.helpers import RunCommand
from tests.helpers import run_git, write_user_rule

from .helpers import (
    BROKEN_CLAUDE_HOOKS,
    COVERAGE_CASES,
    CURSOR_EDIT,
    CURSOR_STOP,
    DOCUMENTED_HOOK_FILES,
    POST_EDIT_UNDER_STOP,
    BrokenHookCase,
    CoverageCase,
    HarnessCase,
    HookFileCase,
    PostEditUnderStopCase,
    ThresholdCase,
    build_hook_arguments,
    make_claude_hooks,
    read_cursor_context,
    read_cursor_followup,
    read_stderr_report,
    remove_hook_event,
)
from .install_helpers import (
    INSTALL_CASES,
    SCOPE_CASES,
    FileState,
    InstallCase,
    ScopeCase,
    ScopePaths,
    make_file_state,
    render,
)
from .uninstall_helpers import REMOVAL_CASES, RemovalCase


@pytest.fixture
def _write_conflicting_personal_rule(user_home: Path) -> None:
    write_user_rule(user_home=user_home, rule_id="sample-error")


@pytest.fixture
def nested_sandbox(fresh_repository: Path, sample_repository: Path) -> Path:
    """A committed lint project in the svc/ folder of a git repository."""
    project = fresh_repository / "svc"
    shutil.copytree(
        sample_repository, project, ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("edited.py", "old_name.py", "removed.py"):
        (project / name).write_text("a = 1\nb = 2\nc = 3\nd = 4\n", encoding="utf-8")
    run_git(fresh_repository, "add", "--all")
    run_git(fresh_repository, "commit", "--quiet", "-m", "add service")
    return project


@pytest.fixture
def change_nested_sandbox(
    nested_sandbox: Path, bare_except_source: str
) -> Callable[[], None]:
    """Break a rule in each kind of uncommitted file, and outside the project."""

    def change() -> None:
        (nested_sandbox / "edited.py").write_text(bare_except_source, encoding="utf-8")
        (nested_sandbox / "staged.py").write_text(bare_except_source, encoding="utf-8")
        run_git(nested_sandbox, "add", "staged.py")
        run_git(nested_sandbox, "mv", "old_name.py", "renamed.py")
        with (nested_sandbox / "renamed.py").open("a", encoding="utf-8") as stream:
            stream.write(bare_except_source)
        run_git(nested_sandbox, "add", "renamed.py")
        (nested_sandbox / "untracked.py").write_text(
            bare_except_source, encoding="utf-8"
        )
        (nested_sandbox / "removed.py").unlink()
        (nested_sandbox.parent / "outside.py").write_text(
            bare_except_source, encoding="utf-8"
        )

    return change


@pytest.fixture
def unborn_sandbox(tmp_path: Path, sample_repository: Path) -> Path:
    """A lint project in a git repository with no commit yet."""
    project = tmp_path / "unborn"
    shutil.copytree(
        sample_repository,
        project,
        ignore=shutil.ignore_patterns("__pycache__", "invalid"),
    )
    run_git(project, "init", "--quiet")
    return project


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
def _lock_to_escaping_symlink_commit(
    *,
    locked_consumer: Path,  # pylint: disable=unused-argument  # locked while main still extracts
    lock_file: Path,
    escaping_symlink_commit: str,
) -> None:
    lock = Lock.read(lock_file)
    entry = lock.sources["team"].model_copy(update={"commit": escaping_symlink_commit})
    write_lock(lock_file, Lock(sources={"team": entry}))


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
def run_hook_with_short_budget(
    monkeypatch: pytest.MonkeyPatch, run_hook: RunCommand
) -> RunCommand:
    """Run a post-edit hook with HOOK_TIMEOUT short enough to expire immediately."""

    def run(
        *,
        repository: Path,
        min_severity: str | None = None,
        **payload: object,
    ) -> subprocess.CompletedProcess[str]:
        with monkeypatch.context() as budget:
            budget.setattr("rulepack.hook.runner.HOOK_TIMEOUT", 0.000001)
            return run_hook(
                repository=repository,
                event="post-edit",
                min_severity=min_severity,
                **payload,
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
def _feed_post_edit_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps({"tool_input": {"file_path": "target.py"}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))


@pytest.fixture
def javascript_rule(lint_sandbox: Path) -> Path:
    return lint_sandbox / "lint" / "rules" / "no_console_log.yml"


@pytest.fixture
def _write_javascript_violation(lint_sandbox: Path, javascript_rule: Path) -> None:
    """A JavaScript finding next to a Python file that only Python rules apply to."""
    javascript_rule.write_text(
        "id: no-console-log\nlanguage: javascript\nseverity: error\n"
        "message: No console.log\nrule:\n  pattern: console.log($A)\n",
        encoding="utf-8",
    )
    (lint_sandbox / "app.js").write_text("console.log(1)\n", encoding="utf-8")
    (lint_sandbox / "main.py").write_text("value = 1\n", encoding="utf-8")


@pytest.fixture
def two_finding_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source + "print(1)\n", encoding="utf-8")
    return target


@pytest.fixture
def many_violating_files_patch(lint_sandbox: Path, bare_except_source: str) -> str:
    """A patch whose findings exceed the report budget."""
    names = [f"mod_{index:02d}.py" for index in range(40)]
    for name in names:
        (lint_sandbox / name).write_text(bare_except_source, encoding="utf-8")
    return "\n".join([
        "*** Begin Patch",
        *[f"*** Add File: {name}\n+pass" for name in names],
        "*** End Patch",
    ])


@pytest.fixture
def two_project_violating_patch(many_violating_files_patch: str) -> str:
    """The violating files patch, repeated under the nested project."""
    nested = many_violating_files_patch.replace("Add File: ", "Add File: nested/")
    return f"{many_violating_files_patch}\n{nested}"


@pytest.fixture
def _copy_violations_to_nested_project(
    lint_sandbox: Path,
    many_violating_files_patch: str,  # pylint: disable=unused-argument  # files exist first
) -> None:
    nested = lint_sandbox / "nested"
    shutil.copytree(lint_sandbox / "lint", nested / "lint")
    shutil.copy(lint_sandbox / ".rulepack.toml", nested)
    for source in lint_sandbox.glob("mod_*.py"):
        shutil.copy(source, nested)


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


@pytest.fixture
def _write_low_severity_target(
    lint_sandbox: Path,
    _write_info_and_hint_rules: None,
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
def run_session_post_edit(lint_sandbox: Path, run_hook: RunCommand) -> RunCommand:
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
def run_two_project_patch(lint_sandbox: Path, run_hook: RunCommand) -> RunCommand:
    nested = lint_sandbox / "nested"
    nested.mkdir()
    (nested / "clean.py").write_text("value = 1\n", encoding="utf-8")

    def run_patch(*, failing: bool = False) -> subprocess.CompletedProcess[str]:
        content = "[scan]\nnot_a_setting = true\n" if failing else ""
        (nested / ".rulepack.toml").write_text(content, encoding="utf-8")

        return run_hook(
            repository=lint_sandbox,
            event="post-edit",
            min_severity="warning",
            session_id="partial",
            tool_name="apply_patch",
            tool_input={
                "command": "*** Update File: target.py\n*** Update File: nested/clean.py\n"
            },
        )

    return run_patch


@pytest.fixture
def _block_session_lock() -> None:
    (locate_state_directory() / SESSION_LOCK_NAME).mkdir(parents=True)


@pytest.fixture
def _write_damaged_session_lock() -> None:
    directory = locate_state_directory()
    directory.mkdir(parents=True)
    (directory / SESSION_LOCK_NAME).write_text(
        "not a database " * 100, encoding="utf-8"
    )


@pytest.fixture
def _block_shared_temp_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put an unopenable lock in the temp directory, as another account's lock is."""
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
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


@pytest.fixture(params=["Edit", "replace"], ids=["claude-edit", "gemini-replace"])
def edit_payload(
    request: pytest.FixtureRequest, violating_target: Path
) -> dict[str, object]:
    return {
        "tool_name": request.param,
        "tool_input": {"file_path": str(violating_target)},
    }


@pytest.fixture
def _install_fake_rulepack(tool_directory: Path, _patch_tool_directories: None) -> None:
    """Put an empty `rulepack` on PATH; doctor must resolve it without running it."""
    for name in ("rulepack", "rulepack.exe"):
        (tool_directory / name).touch(mode=0o755)


@pytest.fixture
def _install_fake_ruff(tool_directory: Path, _patch_tool_directories: None) -> None:
    """Put an empty `ruff` on PATH; doctor must resolve it without running it."""
    for name in ("ruff", "ruff.exe"):
        (tool_directory / name).touch(mode=0o755)


@pytest.fixture
def _write_empty_config(write_config: Callable[..., Path]) -> None:
    write_config("")


@pytest.fixture
def write_hook_file() -> Callable[[Path, object], None]:
    """Write a document as JSON, or a string as-is, creating parent folders."""

    def write(path: Path, document: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = document if isinstance(document, str) else json.dumps(document)
        path.write_text(text, encoding="utf-8")

    return write


@pytest.fixture
def run_doctor(
    *, run_rulepack: RunCommand, git_repository: Path
) -> Callable[[], subprocess.CompletedProcess[str]]:
    return partial(run_rulepack, "hook", "doctor", working_directory=git_repository)


@pytest.fixture(
    params=list(DOCUMENTED_HOOK_FILES.values()), ids=list(DOCUMENTED_HOOK_FILES)
)
def documented_hook_file(request: pytest.FixtureRequest) -> HookFileCase:
    return request.param


@pytest.fixture(params=[b"", b"\xef\xbb\xbf"], ids=["utf8", "utf8-bom"])
def _write_documented_hook_file(
    *,
    request: pytest.FixtureRequest,
    documented_hook_file: HookFileCase,
    git_repository: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    base = user_home if documented_hook_file.in_home else git_repository
    path = base / documented_hook_file.path
    write_hook_file(path, documented_hook_file.document)
    path.write_bytes(request.param + path.read_bytes())


@pytest.fixture(params=list(COVERAGE_CASES.values()), ids=list(COVERAGE_CASES))
def coverage_case(request: pytest.FixtureRequest) -> CoverageCase:
    return request.param


@pytest.fixture
def _write_project_and_user_hooks(
    *,
    coverage_case: CoverageCase,
    git_repository: Path,
    user_home: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(git_repository / coverage_case.project_path, coverage_case.document)
    write_hook_file(user_home / coverage_case.user_path, coverage_case.document)


@pytest.fixture(params=["post-edit", "stop"])
def missing_event_line(
    *,
    request: pytest.FixtureRequest,
    coverage_case: CoverageCase,
    git_repository: Path,
    write_hook_file: Callable[[Path, object], None],
) -> str:
    """Register only one rulepack event; return the CHECK line doctor prints."""
    harness_event = (
        coverage_case.stop_event
        if request.param == "stop"
        else coverage_case.post_edit_event
    )
    write_hook_file(
        git_repository / coverage_case.project_path,
        remove_hook_event(coverage_case.document, harness_event),
    )
    return (
        f"CHECK {coverage_case.harness}: `rulepack hook {request.param}` is not"
        f" registered. Add it under {harness_event}"
    )


@pytest.fixture(
    params=list(POST_EDIT_UNDER_STOP.values()), ids=list(POST_EDIT_UNDER_STOP)
)
def post_edit_under_stop(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> PostEditUnderStopCase:
    case: PostEditUnderStopCase = request.param
    handlers = [
        {"type": "command", "command": command}
        for command in (case.command, "rulepack hook stop")
    ]
    write_hook_file(claude_settings_path, {"hooks": {"Stop": [{"hooks": handlers}]}})
    return case


@pytest.fixture(params=[".", "sub/.."], ids=["same spelling", "other spelling"])
def _use_repository_as_home(
    *,
    request: pytest.FixtureRequest,
    git_repository: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (git_repository / "sub").mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, f"{git_repository}/{request.param}")


@pytest.fixture
def claude_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.json"


@pytest.fixture
def _write_claude_hooks(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, make_claude_hooks())


@pytest.fixture
def _write_non_ascii_hook(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="rulepack hook post-edit 日本"),
    )


@pytest.fixture(
    params=list(BROKEN_CLAUDE_HOOKS.values()), ids=list(BROKEN_CLAUDE_HOOKS)
)
def broken_hooks_failure(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> str:
    """Write one broken Claude Code setup; return the FAIL line doctor prints."""
    case: BrokenHookCase = request.param
    write_hook_file(claude_settings_path, case.document)
    return f"FAIL  Claude Code .claude/settings.json{case.failure}"


@pytest.fixture(params=list(INSTALL_CASES))
def install_harness(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=["project", "user"])
def install_scope(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def settings_path(
    *,
    install_harness: str,
    install_scope: str,
    git_repository: Path,
    user_home: Path,
) -> Path:
    case = INSTALL_CASES[install_harness]
    if install_scope == "user":
        return user_home / case.user_path
    return git_repository / case.project_path


@pytest.fixture(params=["missing", "blank", "empty object", "populated", "installed"])
def file_state(
    *,
    request: pytest.FixtureRequest,
    install_harness: str,
    settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> FileState:
    state = make_file_state(case=INSTALL_CASES[install_harness], state=request.param)
    if state.before is not None:
        write_hook_file(settings_path, "")
        settings_path.write_bytes(state.before.encode())
    return state


@pytest.fixture
def run_install(
    *,
    install_harness: str,
    install_scope: str,
    git_repository: Path,
    run_rulepack: RunCommand,
) -> Callable[[], subprocess.CompletedProcess[str]]:
    scope = ["--global"] if install_scope == "user" else []
    return partial(
        run_rulepack,
        "hook",
        "install",
        "--harness",
        install_harness,
        *scope,
        working_directory=git_repository,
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
def claude_case() -> InstallCase:
    return INSTALL_CASES["claude"]


@pytest.fixture(
    params=[
        "{not json",
        "[]",
        '{"hooks": []}',
        '{"hooks": {"Stop": {}}}',
        '// comment\n{"hooks": {}}',
    ],
    ids=["syntax", "not an object", "hooks list", "event object", "comment"],
)
def broken_text(
    *,
    request: pytest.FixtureRequest,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> str:
    write_hook_file(claude_settings_path, "")
    claude_settings_path.write_bytes(request.param.encode())
    return request.param


@pytest.fixture(params=[b"", b"\xef\xbb\xbf \r\n"], ids=["empty", "bom-whitespace"])
def _write_blank_local_settings(
    git_repository: Path, request: pytest.FixtureRequest
) -> None:
    path = git_repository / ".claude" / "settings.local.json"
    path.parent.mkdir()
    path.write_bytes(request.param)


@pytest.fixture(params=["{not json", None], ids=["syntax", "directory"])
def _write_broken_local_settings(
    *,
    request: pytest.FixtureRequest,
    git_repository: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    path = git_repository / ".claude" / "settings.local.json"
    if request.param is None:
        path.mkdir(parents=True)
    else:
        write_hook_file(path, request.param)


@pytest.fixture
def _write_local_post_edit_under_stop(
    git_repository: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    handler = {"type": "command", "command": "rulepack hook post-edit"}
    write_hook_file(
        git_repository / ".claude" / "settings.local.json",
        {"hooks": {"Stop": [{"hooks": [handler]}]}},
    )


@pytest.fixture
def _write_empty_settings(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(claude_settings_path, {})


@pytest.fixture(params=list(SCOPE_CASES.values()), ids=list(SCOPE_CASES))
def scope_case(request: pytest.FixtureRequest) -> ScopeCase:
    return request.param


@pytest.fixture
def scope_settings_paths(
    *, scope_case: ScopeCase, claude_settings_path: Path, user_home: Path
) -> ScopePaths:
    """The Claude Code settings the case changes and the other scope's."""
    user_path = user_home / ".claude" / "settings.json"
    if "--global" in scope_case.arguments:
        return ScopePaths(chosen=user_path, other=claude_settings_path)
    return ScopePaths(chosen=claude_settings_path, other=user_path)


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
def _write_unknown_hook_event(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(
        claude_settings_path, make_claude_hooks(post_edit="rulepack hook postedit")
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
def run_uninstall(
    *,
    install_harness: str,
    install_scope: str,
    git_repository: Path,
    run_rulepack: RunCommand,
) -> Callable[[], subprocess.CompletedProcess[str]]:
    scope = ["--global"] if install_scope == "user" else []
    return partial(
        run_rulepack,
        "hook",
        "uninstall",
        "--harness",
        install_harness,
        *scope,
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


@pytest.fixture
def claude_local_settings_path(git_repository: Path) -> Path:
    return git_repository / ".claude" / "settings.local.json"


@pytest.fixture(params=["", "\ufeff"], ids=["utf8", "utf8-bom"])
def populated_text(install_harness: str, request: pytest.FixtureRequest) -> str:
    text = render(INSTALL_CASES[install_harness].populated, indent=4)
    return f"{request.param}{text}"


@pytest.fixture
def _write_populated_settings(
    *,
    populated_text: str,
    settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(settings_path, "")
    settings_path.write_bytes(populated_text.encode())


@pytest.fixture(params=list(REMOVAL_CASES.values()), ids=list(REMOVAL_CASES))
def removal_case(request: pytest.FixtureRequest) -> RemovalCase:
    return request.param


@pytest.fixture
def _write_removal_settings(
    *,
    removal_case: RemovalCase,
    claude_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_settings_path, render(removal_case.before))


@pytest.fixture
def _write_chained_hook(
    claude_settings_path: Path, write_hook_file: Callable[[Path, object], None]
) -> None:
    write_hook_file(
        claude_settings_path,
        make_claude_hooks(post_edit="format && rulepack hook post-edit"),
    )


@pytest.fixture
def _write_local_hooks(
    claude_local_settings_path: Path,
    write_hook_file: Callable[[Path, object], None],
) -> None:
    write_hook_file(claude_local_settings_path, make_claude_hooks())


@pytest.fixture
def claude_settings_target(tmp_path: Path) -> Path:
    """A dotfiles copy of the hooks, outside the project."""
    return tmp_path / "dotfiles.json"


@pytest.fixture
def _link_claude_settings(
    claude_settings_path: Path, claude_settings_target: Path
) -> None:
    claude_settings_target.write_text(json.dumps(make_claude_hooks()), encoding="utf-8")
    claude_settings_path.parent.mkdir()
    try:
        claude_settings_path.symlink_to(claude_settings_target)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")
