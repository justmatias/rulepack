import json
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
import yaml

from tests import run_git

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
        'scan.exclude = ["src/*.py", "**/generated.py", "/root.py", "vendor", "cache/"]\n'
        'fixtures.invalid = ["invalid", "-bad.py", "bad[1].py", "cases{a,b}"]\n',
        encoding="utf-8",
    )
    for name in scan_paths:
        path = lint_sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    run_git(lint_sandbox, "add", "--", *scan_paths)


@pytest.fixture
def scan_mode_argument_sets(scan_paths: list[str]) -> list[tuple[str, ...]]:
    """A full, explicit, changed and staged scan of the files _stage_scan_files adds."""
    return [
        (),
        ("--files", *scan_paths),
        ("--changed", "--base-ref", "HEAD"),
        ("--changed", "--staged"),
    ]


@pytest.fixture
def scan_finding_paths() -> set[str]:
    """The scan_paths that no exclusion or invalid fixture hides."""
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
def declare_invalid_fixture(lint_sandbox: Path) -> Callable[[str], None]:
    """Point the sandbox's [fixtures].invalid at one other path."""

    def declare(name: str) -> None:
        config = lint_sandbox / ".rulepack.toml"
        content = config.read_text(encoding="utf-8")
        config.write_text(
            content.replace('invalid = ["invalid"]', f'invalid = ["{name}"]'),
            encoding="utf-8",
        )

    return declare


@pytest.fixture
def _move_checks_to_custom_folder(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint").rename(lint_sandbox / "checks")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'checks_dir = "checks"\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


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


@pytest.fixture(params=[["--help"], ["version", "--help"]])
def help_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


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
        "sg: summary|rule: effectiveRuleCount=1,skippedRuleCount=0\n",
        "sg: entity|rule|sample: finalSeverity=Hint\n",
    ],
    ids=["no-severity-line", "no-rule-summary"],
)
def _stub_unrecognized_inspect_output(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 0, "", request.param)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed)


@pytest.fixture(params=["on", "off", "yes", "no", "2024-01-01", "0o7"])
def unquoted_test_directory_name(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        ("--only", "rules", "--skip", "rules"),
        ("--only", "rules", "--skip", "rules", "--json"),
        ("--skip", "rules", "fixtures", "packs"),
        ("--skip", "rules", "fixtures", "packs", "--json"),
    ],
    ids=["only-and-skip", "only-and-skip-json", "skip-all", "skip-all-json"],
)
def empty_step_selection(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture
def run_test(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict[str, Any]]]:
    def run(*arguments: str) -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "test", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture
def _clean_invalid_fixtures(lint_sandbox: Path) -> None:
    for path in (lint_sandbox / "invalid").rglob("*.py"):
        path.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def _declare_missing_fixture(declare_invalid_fixture: Callable[[str], None]) -> None:
    declare_invalid_fixture("missing")


@pytest.fixture
def _write_sgconfig_without_tests_to_checks_dir(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )


@pytest.fixture
def _nest_failing_rule_test(lint_sandbox: Path) -> None:
    """Move the rule tests one folder down and make sample-error's test fail."""
    tests = lint_sandbox / "lint" / "rule-tests"
    nested = tests / "nested"
    nested.mkdir()
    for path in tests.glob("*.yml"):
        path.rename(nested / path.name)
    test = nested / "sample-error-test.yml"
    bare_except = "valid:\n  - |\n    try:\n        run()\n    except:\n        pass"
    test.write_text(
        test.read_text(encoding="utf-8").replace("valid:", bare_except, 1),
        encoding="utf-8",
    )


@pytest.fixture
def _remove_rule_tests_leaving_a_subfolder(lint_sandbox: Path) -> None:
    tests = lint_sandbox / "lint" / "rule-tests"
    for path in tests.glob("*.yml"):
        path.unlink()
    (tests / "nested").mkdir()


@pytest.fixture
def protected_cli_modules(repository_root: Path) -> set[str]:
    pyproject = tomllib.loads(
        (repository_root / "pyproject.toml").read_text(encoding="utf-8")
    )
    contracts = pyproject["tool"]["importlinter"]["contracts"]
    contract_name = "Feature CLI imports are limited to their entry point callers"
    for contract in contracts:
        if contract["name"] == contract_name:
            return set(contract["protected_modules"])
    raise AssertionError(f"Missing import-linter contract {contract_name!r}")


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
def _fail_git_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "subprocess.run", Mock(side_effect=FileNotFoundError("missing executable"))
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
