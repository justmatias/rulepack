import contextlib
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from rulepack.config import (
    ResolvedConfig,
    Severity,
    find_config_path,
    find_git_root,
    find_user_rules,
    resolve_config,
)
from rulepack.engine import ToolNotFoundError
from rulepack.errors import OperationalError
from rulepack.lint import StepResult, select_files
from rulepack.rules import keep_scanned_files, open_lint_sgconfig
from rulepack.utils import TIMING_PREFIX, Settings

from .format import (
    POST_EDIT_CHAR_BUDGET,
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    ProjectScan,
    format_project_label,
)
from .harnesses import HookInput
from .policy import filter_scan_result
from .session import HookScan, HookSession

DEFAULT_MIN_SEVERITY: dict[str, Severity] = {"post-edit": "error", "stop": "warning"}
# Below Antigravity and Cursor defaults (~30s); Claude Code and Codex default to 600s.
HOOK_TIMEOUT = 10.0


def run_lint(*, root: Path, arguments: list[str], timeout: float) -> HookScan:
    command = [
        sys.executable,
        "-P",
        "-m",
        "rulepack.hook.scan_worker",
        *arguments,
    ]
    # Files let a timed-out lint process return without waiting for a child's pipes.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        completed = subprocess.run(
            command,
            cwd=root,
            stdout=output,
            stderr=errors,
            timeout=timeout,
            check=False,
        )
        if completed.returncode:
            errors.seek(0)
            raise RuntimeError(errors.read().decode("utf-8", errors="replace").strip())
        if Settings.RULEPACK_TIMING_ENABLED:
            errors.seek(0)
            for line in errors.read().decode("utf-8", errors="replace").splitlines():
                if line.startswith(TIMING_PREFIX):
                    sys.stderr.write(line + "\n")
        output.seek(0)
        return HookScan.model_validate_json(output.read())


def resolve_hook_config(start: Path) -> ResolvedConfig | None:
    config = resolve_config(start=start)
    if config.file or find_user_rules():
        return config
    return None


def group_paths_by_project(
    directory: Path, paths: list[Path]
) -> dict[Path, list[Path]]:
    """The edited paths inside the workspace, keyed by the project config's folder."""
    workspace = find_git_root(directory) or directory
    projects: dict[Path, list[Path]] = {}
    user_rules = find_user_rules()
    for path in paths:
        if not path.is_relative_to(workspace):
            continue
        git_root = find_git_root(path.parent)
        start = path.parent if git_root else directory
        config = find_config_path(start, git_root)
        if config and path.is_relative_to(config.parent):
            projects.setdefault(config.parent, []).append(path)
        elif config is None and user_rules:
            projects.setdefault(git_root or directory, []).append(path)
    return projects


def keep_files_with_rules(config: ResolvedConfig, files: list[Path]) -> list[Path]:
    """The files a project rule applies to, so other edits skip the worker."""
    if not files:
        return files
    # On a config error keep every file, so the worker reports the error.
    with (
        contextlib.suppress(
            OperationalError, yaml.YAMLError, OSError, ToolNotFoundError
        ),
        open_lint_sgconfig(config=config, user_rules=find_user_rules()) as opened,
    ):
        return keep_scanned_files(sgconfig=opened.path, root=config.root, files=files)
    return files


class HookRunner(BaseModel):
    started: float = Field(description="Monotonic start shared by all project scans.")
    min_severity: Severity | None = Field(
        default=None,
        description="The --min-severity flag; unset uses the event's default.",
    )
    include_notes: bool = Field(
        default=False, description="Show rule notes in the report."
    )
    event: str = Field(description="Hook operation requested by the CLI.")

    def scan(self, payload: HookInput) -> Iterator[ProjectScan]:
        if self.event == "post-edit":
            yield from self._scan_edited_projects(payload)
        elif not payload.continuation:
            yield self._scan_changed_files(
                directory=payload.directory, session=payload.session_id
            )

    def report(self, pending: list[ProjectScan]) -> list[str]:
        command = "rulepack lint --json"
        if find_user_rules():
            command += " --personal-rules"
        if self.event == "stop":
            command += " --changed"
        formatter = FindingsFormatter(
            include_notes=self.include_notes,
            char_budget=STOP_CHAR_BUDGET
            if self.event == "stop"
            else POST_EDIT_CHAR_BUDGET,
            retrieval_command=command,
        )
        return HookSession.report(pending, formatter)

    def _scan_files(
        self,
        *,
        config: ResolvedConfig,
        arguments: list[str],
        session: str,
    ) -> ProjectScan:
        min_severity = self.min_severity or DEFAULT_MIN_SEVERITY[self.event]
        deadline = self.started + HOOK_TIMEOUT
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("rulepack lint", HOOK_TIMEOUT)
        scan = run_lint(root=config.root, arguments=arguments, timeout=remaining)
        if not session.strip() or scan.skipped or scan.has_engine_error():
            return ProjectScan(scan=filter_scan_result(scan, min_severity=min_severity))
        return HookSession(
            scan=scan,
            session=session,
            root=config.root,
            threshold=min_severity,
            deadline=deadline,
        )

    def _scan_changed_files(
        self,
        *,
        directory: Path,
        session: str,
    ) -> ProjectScan:
        """The changed files' findings not yet reported in this session."""
        config = resolve_hook_config(directory)
        if config is None or (config.git_root is None and config.file is None):
            return ProjectScan(scan=StepResult(ok=True))
        return self._scan_files(
            config=config,
            arguments=["--changed"],
            session=session,
        )

    def _scan_edited_projects(
        self,
        payload: HookInput,
    ) -> Iterator[ProjectScan]:
        directory = payload.directory
        projects = group_paths_by_project(directory, payload.paths)
        for root, paths in sorted(projects.items()):
            config = resolve_hook_config(root)
            files = (
                keep_files_with_rules(config, select_files(config, paths))
                if config
                else []
            )
            if not files:
                continue
            assert config is not None
            delivery = self._scan_files(
                config=config,
                arguments=["--files", *[str(path) for path in files]],
                session=payload.session_id,
            )
            if len(projects) > 1:
                delivery.project = format_project_label(
                    root=root, workspace=find_git_root(directory) or directory
                )
            yield delivery
