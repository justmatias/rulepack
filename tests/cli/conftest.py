import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from tests.helpers import run_git

from .helpers import write_user_rule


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
    (lint_sandbox / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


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
def user_home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture(autouse=True)
def _isolate_user_home(user_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(user_home))


@pytest.fixture
def _write_personal_rule(user_home: Path, sample_repository: Path) -> None:
    write_user_rule(
        user_home=user_home,
        lint_sandbox=sample_repository,
        rule_id="personal-error",
    )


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
