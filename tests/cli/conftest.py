import io
import json
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
import yaml

from rulepack import cli
from rulepack.engine import ToolNotFoundError
from tests.helpers import (
    INVERTED_SAMPLE_ERROR_TEST,
    run_git,
    write_broken_rule,
    write_user_rule,
)

from .helpers import SharedRuleIdCase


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


@pytest.fixture(
    params=["pack", "personal"], ids=["shared-pack-id", "shared-personal-id"]
)
def shared_rule_id_case(
    *,
    request: pytest.FixtureRequest,
    locked_consumer: Path,
    lint_sandbox: Path,
    user_home: Path,
) -> SharedRuleIdCase:
    """A repository whose local rule shares an ID with a pack or personal rule."""
    if request.param == "pack":
        repository = locked_consumer
        checks = repository / "lint"
        (checks / "rules").mkdir(parents=True, exist_ok=True)
        (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
        local_rule = checks / "rules" / "local.yml"
        local_rule.write_text(
            "id: sample-error\nlanguage: Python\nseverity: error\n"
            "message: Local rule\nrule: {pattern: never_called()}\n",
            encoding="utf-8",
        )
        lint_arguments: tuple[str, ...] = ()
    else:
        repository = lint_sandbox
        write_user_rule(user_home=user_home, rule_id="sample-error")
        local_rule = repository / "lint" / "rules" / "sample-error.yml"
        lint_arguments = ("--personal-rules",)
    (repository / "target.py").write_text(
        "try:\n    value = 1\nexcept:\n    raise\n", encoding="utf-8"
    )
    return SharedRuleIdCase(
        repository=repository,
        local_rule=local_rule,
        lint_arguments=lint_arguments,
    )


@pytest.fixture(params=["broken-rule", "missing-ast-grep"])
def rule_failure(
    *,
    request: pytest.FixtureRequest,
    shared_rule_id_case: SharedRuleIdCase,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    """Make the scan fail and return a detail the failure report includes."""
    if request.param == "broken-rule":
        write_broken_rule(shared_rule_id_case.repository)
        return "broken.yml"

    def raise_not_found(name: str) -> str:
        raise ToolNotFoundError(f"'{name}' was not found")

    for module in ("rulepack.engine.inspection", "rulepack.engine.scan"):
        monkeypatch.setattr(f"{module}.locate_tool", raise_not_found)
    return "'ast-grep' was not found"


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
        yaml.YAMLError("bad yaml"),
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
        "rulepack.cli.commands.hook.HookRunner.scan",
        Mock(side_effect=hook_operational_error),
    )


@pytest.fixture
def _feed_empty_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))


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
def bare_except_source() -> str:
    return "try:\n    value = 1\nexcept:\n    raise\n"


@pytest.fixture
def violating_target(lint_sandbox: Path) -> Path:
    return lint_sandbox / "target.py"


@pytest.fixture
def _write_violating_target(violating_target: Path, bare_except_source: str) -> None:
    violating_target.write_text(bare_except_source, encoding="utf-8")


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
