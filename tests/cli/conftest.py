import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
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
    """A full, explicit, changed and staged scan of the files _stage_scan_files adds."""
    return [
        (),
        ("--files", *scan_paths),
        ("--changed", "--base-ref", "HEAD"),
        ("--changed", "--staged"),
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
