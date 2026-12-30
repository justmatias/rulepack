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
from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import (
    ChangedLines,
    ChangedSelection,
    EmptySelection,
    ExplicitFiles,
    Finding,
    FindingsLintRun,
    FullScan,
    JsonScanResult,
    ScanSelection,
)
from rulepack.core.ports import RuleEngine, WorkspaceVcs
from tests.conftest import FindingFactory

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

    def build(result: JsonScanResult) -> RuleEngine:
        scanner = replace(fake_scanner, json=result)
        return replace(fake_engine, project=replace(fake_project, scanner=scanner))

    return build


@pytest.fixture
def findings_run(make_config: Callable[..., ResolvedConfig]) -> FindingsLintRun:
    return FindingsLintRun(config=make_config())


@pytest.fixture
def file_on_another_drive(
    *, project_root: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    target = project_root.parent / "other drive.py"
    relative_to = Path.relative_to

    def refuse_target(path: Path, other: Path, **options: bool) -> Path:
        if path == target:
            raise ValueError("path and root are on different drives")
        return relative_to(path, other, **options)

    monkeypatch.setattr(Path, "relative_to", refuse_target)
    return target


@pytest.fixture
def nested_project(project_root: Path) -> Path:
    return project_root / "project"


@pytest.fixture
def nested_projects(
    *,
    project_root: Path,
    nested_project: Path,
    make_config: Callable[..., ResolvedConfig],
) -> FakeProjectStore:
    config = make_config(root=nested_project, git_root=project_root)
    return FakeProjectStore(
        configs={nested_project: config},
        files={
            nested_project / "kept.py": "x = 1\n",
            nested_project / "untracked.py": "x = 1\n",
            nested_project / "notes.txt": "notes\n",
            project_root / "outside.py": "x = 1\n",
        },
    )


@pytest.fixture
def nested_changed_vcs(nested_project: Path) -> WorkspaceVcs:
    return FakeWorkspaceVcs(
        changes=ChangedSelection(
            files=[nested_project / "notes.txt", nested_project / "untracked.py"],
            diff_base="HEAD",
        ),
        changed_lines=ChangedLines(),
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
    arguments, kind, expected = request.param
    if "files" in arguments:
        files = [nested_project / name for name in arguments["files"]]
        arguments = {**arguments, "files": files}
    return arguments, kind, expected
