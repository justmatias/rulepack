from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.core.models.lint import (
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    Finding,
    FindingsLintRun,
    FullScan,
    JsonScanResult,
    ScanSelection,
)
from rulepack.core.ports import RuleEngine
from tests.conftest import FindingFactory
from tests.helpers.integration import PROJECT_STORE

from .helpers import BuildJsonEngine


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture
def build_json_engine(
    *,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
) -> BuildJsonEngine:
    """A fake engine whose JSON scan has the given result."""

    def build(result: JsonScanResult) -> RuleEngine:
        scanner = replace(fake_scanner, json=result)
        return replace(fake_engine, project=replace(fake_project, scanner=scanner))

    return build


@pytest.fixture
def findings_run(lint_sandbox: Path) -> FindingsLintRun:
    """A full findings scan of the sandbox."""
    return FindingsLintRun(config=PROJECT_STORE.resolve_config(start=lint_sandbox))


@pytest.fixture
def nested_project(feature_repository: Path, commit: Callable[..., None]) -> Path:
    """A project in a subfolder of feature_repository."""
    project = feature_repository / "project"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "kept.py").write_text("x = 1\n", encoding="utf-8")
    commit(feature_repository)
    return project


@pytest.fixture
def _change_nested_project(nested_project: Path) -> None:
    """Add an untracked file and changes the scan leaves out."""
    (nested_project / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    (nested_project / "notes.txt").write_text("notes\n", encoding="utf-8")
    (nested_project.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")


@pytest.fixture(params=[False, True], ids=["nothing-changed", "all-excluded"])
def _leave_no_changed_file_to_scan(
    request: pytest.FixtureRequest, nested_project: Path
) -> None:
    """Leave the project unchanged, or change only files its config excludes."""
    if request.param:
        (nested_project / ".rulepack.toml").write_text(
            '[scan]\nexclude = ["**"]\n', encoding="utf-8"
        )


@pytest.fixture(
    params=[
        ({}, FullScan, []),
        ({"files": []}, EmptySelection, []),
        (
            {"files": ["kept.py", "missing.py", "notes.txt"]},
            ExplicitFiles,
            ["kept.py", "notes.txt"],
        ),
        (
            {"changed": True, "base_ref": "HEAD"},
            ChangedSelection,
            ["notes.txt", "untracked.py"],
        ),
    ],
    ids=["full", "empty", "explicit", "changed"],
)
def scan_selection_case(
    request: pytest.FixtureRequest, nested_project: Path
) -> tuple[dict[str, Any], type[ScanSelection], list[str]]:
    """select_scan arguments for nested_project, and what they select."""
    arguments, kind, expected = request.param
    if "files" in arguments:
        files = [nested_project / name for name in arguments["files"]]
        arguments = {**arguments, "files": files}
    return arguments, kind, expected


@pytest.fixture
def project_without_git(tmp_path: Path) -> Path:
    project = tmp_path / "plain"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    return project


@pytest.fixture
def linked_project(nested_project: Path, tmp_path: Path) -> Path:
    """A symlink to nested_project."""
    link = tmp_path / "link"
    try:
        link.symlink_to(nested_project, target_is_directory=True)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")
    return link
