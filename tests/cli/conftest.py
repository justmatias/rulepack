import errno
import io
import json
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from rulepack import cli
from rulepack.sgconfig import YamlReadError
from tests.helpers import INVERTED_SAMPLE_ERROR_TEST, run_git, write_user_rule

from .helpers import write_broken_rule


@pytest.fixture
def run_rulepack(
    *,
    repository_root: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        command: str, *arguments: str, working_directory: Path = repository_root
    ) -> subprocess.CompletedProcess[str]:
        cli_arguments = [command, *arguments]
        capsys.readouterr()
        root_logger = logging.getLogger()
        package_logger = logging.getLogger("rulepack")
        previous_level = root_logger.level
        previous_package_level = package_logger.level
        try:
            with monkeypatch.context() as invocation:
                invocation.chdir(working_directory)
                invocation.setattr(root_logger, "handlers", [])
                return_code = cli.main(cli_arguments)
        finally:
            root_logger.setLevel(previous_level)
            package_logger.setLevel(previous_package_level)
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(
            cli_arguments, return_code, captured.out, captured.err
        )

    return run


@pytest.fixture
def scan(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[..., tuple[int, dict[str, Any]]]:
    def run(repository: Path, *arguments: str) -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=repository
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture
def local_ignore_file(locked_consumer: Path) -> Path:
    return locked_consumer / "lint" / "rules" / ".ignore"


@pytest.fixture
def _ignore_local_check_with_pack_id(
    local_ignore_file: Path,
    _write_local_check_with_pack_id: None,  # pylint: disable=unused-argument  # the rule folder exists first
) -> None:
    """An ignore file that makes ast-grep skip the repo's sample-error."""
    local_ignore_file.write_text("local.yml\n", encoding="utf-8")


@pytest.fixture
def scan_paths() -> list[str]:
    return [
        "adjacent.py",
        "./-bad.py",
        "bad1.py",
        "bad[1].py",
        "cases{a,b}/bad.py",
        "sub/cases{a,b}/bad.py",
        "generated.py",
        "root.py",
        "src/bad.py",
        "src/sub/bad.py",
        "sub/cache/bad.py",
        "sub/generated.py",
        "sub/root.py",
        "sub/vendor/bad.py",
    ]


@pytest.fixture
def _stage_scan_files(lint_sandbox: Path, scan_paths: list[str]) -> None:
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        r"""scan.exclude = [
    "src/*.py", "**/generated.py", "/root.py", "vendor", "cache/",
    "/invalid/**", "/-bad.py", "/bad[[]1[]].py", '/cases\{a,b\}/',
]
""",
        encoding="utf-8",
    )
    for name in scan_paths:
        path = lint_sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    run_git(lint_sandbox, "add", "--", *scan_paths)


@pytest.fixture
def scan_mode_argument_sets(scan_paths: list[str]) -> list[tuple[str, ...]]:
    """A full, explicit and changed scan of the files _stage_scan_files adds."""
    return [
        (),
        tuple(scan_paths),
        ("--changed", "--base-ref", "HEAD"),
    ]


@pytest.fixture
def scan_finding_paths() -> set[str]:
    """The scan_paths that no exclusion hides."""
    return {
        "src/sub/bad.py",
        "sub/root.py",
        "adjacent.py",
        "bad1.py",
        "sub/cases{a,b}/bad.py",
    }


@pytest.fixture
def _write_broken_rule(lint_sandbox: Path) -> None:
    write_broken_rule(lint_sandbox)


@pytest.fixture
def sample_error_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_error.py"


@pytest.fixture
def _commit_warning_on_origin_develop(
    lint_sandbox: Path, commit: Callable[..., None]
) -> None:
    """Commit a warning on origin/develop and check out a clean branch from it."""
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "develop")
    (lint_sandbox / "target.py").write_text("print(1)\n", encoding="utf-8")
    commit(lint_sandbox)
    run_git(lint_sandbox, "update-ref", "refs/remotes/origin/develop", "HEAD")
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")


@pytest.fixture
def _write_personal_rule(user_home: Path) -> None:
    write_user_rule(user_home=user_home, rule_id="personal-error")


@pytest.fixture
def write_rule(git_repository: Path) -> Callable[..., None]:
    """Write one file to the repo's lint/rules folder."""

    def write(content: str, name: str = "sample.yml") -> None:
        rules = git_repository / "lint" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(content, encoding="utf-8")

    return write


@pytest.fixture(
    params=[
        OSError("failed to run 'ast-grep': too long"),
        YamlReadError("bad yaml"),
    ],
    ids=["tool-launch-error", "yaml-error"],
)
def hook_operational_error(request: pytest.FixtureRequest) -> Exception:
    return request.param


@pytest.fixture
def _fail_hook_scan(
    hook_operational_error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "rulepack.hook.runner.HookRunner.scan",
        Mock(side_effect=hook_operational_error),
    )


@pytest.fixture
def _feed_empty_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))


@pytest.fixture
def _feed_undecodable_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(b"\xff"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", stdin)


@pytest.fixture
def tool_launch_error() -> OSError:
    return OSError(206, "The filename or extension is too long")


@pytest.fixture
def _fail_tool_launch(
    tool_launch_error: OSError, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=tool_launch_error))


@pytest.fixture
def config_permission_error() -> PermissionError:
    return PermissionError(13, "Permission denied", ".rulepack.toml")


@pytest.fixture
def _deny_config_read(
    config_permission_error: PermissionError, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "rulepack.cli.commands.config.resolve_config",
        Mock(side_effect=config_permission_error),
    )


@pytest.fixture
def _raise_key_error_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "rulepack.cli.commands.config.resolve_config",
        Mock(side_effect=KeyError("unexpected-bug")),
    )


@pytest.fixture(
    params=[
        ("lint", "--json"),
        ("config", "--rules"),
        ("config", "--rules", "--json"),
    ],
    ids=["lint-json", "config-rules-text", "config-rules-json"],
)
def inspection_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(
    params=[((), "Missing command"), (("unknown",), "No such command")],
    ids=["missing", "unknown"],
)
def invalid_root_command(request: pytest.FixtureRequest) -> tuple[tuple[str, ...], str]:
    return request.param


@pytest.fixture(
    params=[(("--version",), []), (("test", "--help"), ["rulepack.cli.commands.test"])],
    ids=["version", "one-command"],
)
def command_imports(
    request: pytest.FixtureRequest,
) -> tuple[tuple[str, ...], list[str]]:
    return request.param


@pytest.fixture
def _set_cp1252_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")


@pytest.fixture
def _select_non_ascii_pack(source_work: Path, path_consumer: Path) -> None:
    (source_work / "packs.toml").write_text(
        '[packs."日本"]\nchecks = ["sample-error"]\n', encoding="utf-8"
    )
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("python-core", "日本"),
        encoding="utf-8",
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
def _invert_source_examples(source_work: Path) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )


@pytest.fixture(params=["pack", "personal"])
def shared_id_repository(request: pytest.FixtureRequest) -> Path:
    """A repo whose local sample-error shares its ID with a pack or personal rule."""
    if request.param == "pack":
        request.getfixturevalue("_write_local_check_with_pack_id")
        return request.getfixturevalue("locked_consumer")
    request.getfixturevalue("_write_user_rules")
    return request.getfixturevalue("lint_sandbox")


@pytest.fixture
def _write_uncommitted_file(shared_id_repository: Path) -> None:
    (shared_id_repository / "edited.py").write_text("print(1)\n", encoding="utf-8")


@pytest.fixture(
    params=["broken.yml", "'ast-grep' was not found"],
    ids=["broken-rule", "missing-ast-grep"],
)
def ast_grep_error(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _cause_ast_grep_error(
    *,
    request: pytest.FixtureRequest,
    ast_grep_error: str,
    shared_id_repository: Path,
) -> None:
    if ast_grep_error == "broken.yml":
        write_broken_rule(shared_id_repository)
    else:
        request.getfixturevalue("_hide_ast_grep")


@pytest.fixture
def run_through_typer(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """run_rulepack with the fast path declining every invocation."""

    def run(
        command: str, *arguments: str, working_directory: Path
    ) -> subprocess.CompletedProcess[str]:
        with monkeypatch.context() as invocation:
            invocation.setattr("rulepack.cli.dispatch.parse", lambda _argv: None)
            return run_rulepack(
                command, *arguments, working_directory=working_directory
            )

    return run


@pytest.fixture(
    params=[
        (),
        ("--json",),
        ("--personal-rules", "--json"),
        ("target.py",),
        ("--json", "target.py", "target.py", "--json"),
        ("--", "target.py"),
        ("target.py", "--", "--json", "-h"),
        ("--",),
        ("-",),
        ("",),
        ("--changed",),
        ("--changed", "--json", "--changed"),
        ("--changed", "--base-ref", "HEAD"),
        ("--changed", "--base-ref=HEAD", "--changed-lines"),
        ("--changed-lines", "--changed", "--base-ref", "nope", "--base-ref=HEAD"),
        ("--changed", "--base-ref=", "--json"),
    ],
    ids=" ".join,
)
def fast_lint_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(
    params=[
        ("lint", "-h"),
        ("lint", "--help"),
        ("lint", "--unknown"),
        ("lint", "-x"),
        ("lint", "--json=1"),
        ("lint", "--base-ref"),
        ("lint", "--changed", "--base-ref", "-x"),
        ("lint", "--changed", "--base-ref=-x"),
        ("lint", "--changed", "--base-ref", "--"),
        ("lint", "--changed", "target.py"),
        ("lint", "--base-ref", "HEAD"),
        ("lint", "--changed-lines"),
        ("hook", "post-edit", "-h"),
        ("hook", "post-edit", "extra"),
        ("hook", "post-edit", "--"),
        ("hook", "stop", "--min-severity"),
        ("hook", "stop", "--min-severity", "bogus"),
        ("hook", "stop", "--min-severity=ERROR"),
        ("hook", "stop", "--min-severity=bogus", "--min-severity=error"),
        ("hook", "--", "stop"),
        ("hook",),
        ("hook", "doctor", "--help"),
        ("--version",),
        ("--", "lint"),
        (),
    ],
    ids=" ".join,
)
def typer_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(params=["post-edit", "stop"])
def fast_hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        (),
        ("--min-severity", "error"),
        ("--min-severity=hint",),
        ("--min-severity", "info", "--min-severity=warning"),
    ],
    ids=" ".join,
)
def fast_hook_invocation(
    request: pytest.FixtureRequest, fast_hook_event: str
) -> tuple[str, ...]:
    return ("hook", fast_hook_event, *request.param)


@pytest.fixture
def feed_edit_payload(
    lint_sandbox: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    """Put a fresh payload, naming no session, on stdin for one hook call."""

    def feed() -> None:
        payload = {
            "cwd": str(lint_sandbox),
            "tool_input": {"file_path": "target.py"},
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    return feed


@pytest.fixture(
    params=[EOFError, KeyboardInterrupt, "broken-pipe", "permission"],
    ids=["eof", "interrupt", "broken-pipe", "permission"],
)
def lint_interruption(request: pytest.FixtureRequest) -> BaseException:
    errors = {
        "broken-pipe": OSError(errno.EPIPE, "Broken pipe"),
        "permission": PermissionError(13, "Permission denied"),
    }
    return errors.get(request.param) or request.param()


@pytest.fixture
def _interrupt_lint(
    lint_interruption: BaseException, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "rulepack.cli.lint.resolve_config", Mock(side_effect=lint_interruption)
    )


@pytest.fixture
def _deny_file_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "access", lambda *_args: False)


@pytest.fixture(
    params=[
        ("lint",),
        ("lint", "--changed", "--base-ref", "HEAD", "--json"),
        ("lint", "target.py"),
        ("hook", "post-edit"),
        ("hook", "stop"),
    ],
    ids=" ".join,
)
def hot_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture
def unused_modules(hot_arguments: tuple[str, ...]) -> list[str]:
    """Modules the hot command must not import."""
    modules = [
        "typer",
        "tomlkit",
        "difflib",
        "rulepack.cli.application",
        "rulepack.hook.setup",
    ]
    if hot_arguments == ("lint",):
        modules.append("wcmatch")
    return modules
