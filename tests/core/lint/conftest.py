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
from rulepack.adapters.vcs.fake import FakeWorkspaceVcs
from rulepack.core.lint import run_lint_scan, select_scan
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
    find_diff_base,
    list_findings,
)
from rulepack.core.ports import LintPorts, RuleEngine, WorkspaceVcs
from tests.conftest import FindingFactory
from tests.helpers.integration import PROJECT_STORE, run_git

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
def file_on_another_drive(
    *, tmp_path: Path, bare_except_source: str, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Simulate Windows drive boundaries without requiring a second volume."""
    target = (tmp_path / "other drive.py").resolve()
    target.write_text(bare_except_source, encoding="utf-8")
    relative_to = Path.relative_to

    def refuse_target(path: Path, other: Path, **options: bool) -> Path:
        if path == target:
            raise ValueError("path and root are on different drives")
        return relative_to(path, other, **options)

    monkeypatch.setattr(Path, "relative_to", refuse_target)
    return target


@pytest.fixture
def nested_project(git_repository: Path) -> Path:
    """A project in a subfolder of a git repository."""
    project = git_repository / "project"
    project.mkdir()
    (project / ".rulepack.toml").write_text("", encoding="utf-8")
    (project / "kept.py").write_text("x = 1\n", encoding="utf-8")
    return project


@pytest.fixture
def _change_nested_project(nested_project: Path) -> None:
    """Add an untracked file and changes the scan leaves out."""
    (nested_project / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    (nested_project / "notes.txt").write_text("notes\n", encoding="utf-8")
    (nested_project.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def _exclude_nested_project(nested_project: Path) -> None:
    """Make nested_project's config exclude every file."""
    (nested_project / ".rulepack.toml").write_text(
        '[scan]\nexclude = ["**"]\n', encoding="utf-8"
    )


@pytest.fixture
def nested_changed_vcs(nested_project: Path) -> WorkspaceVcs:
    """A fake VCS reporting the uncommitted files inside nested_project."""
    return FakeWorkspaceVcs(
        changes=ChangedSelection(
            files=[nested_project / "notes.txt", nested_project / "untracked.py"],
            diff_base="HEAD",
        ),
        changed_lines=ChangedLines(),
    )


@pytest.fixture
def empty_vcs() -> WorkspaceVcs:
    return FakeWorkspaceVcs(changes=EmptySelection(), changed_lines=ChangedLines())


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


@pytest.fixture
def unborn_file(lint_sandbox: Path) -> Path:
    """A staged, clean target.py in a repository with no commits."""
    run_git(lint_sandbox, "update-ref", "-d", "HEAD")
    target = lint_sandbox / "target.py"
    target.write_text("x = 1\n", encoding="utf-8")
    run_git(lint_sandbox, "add", target.name)
    return target


@pytest.fixture
def find_changed_line_locations(
    lint_sandbox: Path, lint_ports: LintPorts
) -> Callable[[], list[tuple[str, int]]]:
    """Lint the sandbox's changed lines, as `lint --changed --changed-lines` does."""

    def find() -> list[tuple[str, int]]:
        config = PROJECT_STORE.resolve_config(start=lint_sandbox)
        selection = select_scan(
            config=config, vcs=lint_ports.vcs, projects=PROJECT_STORE, changed=True
        )
        run = FindingsLintRun(
            config=config,
            selection=selection,
            changed_lines_base=find_diff_base(selection),
        )
        step = run_lint_scan(run=run, ports=lint_ports).step
        return [(finding.file, finding.line) for finding in list_findings(step)]

    return find
