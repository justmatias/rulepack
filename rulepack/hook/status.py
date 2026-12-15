import json
import shlex
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from rulepack.config import (
    ConfigError,
    find_config_path,
    find_git_root,
    find_user_rules,
    resolve_config,
)

Scope = Literal["project", "global"]
FileState = Literal["present", "missing", "unreadable"]
ProjectHookState = Literal["enabled", "inactive", "unreadable"]
HookAction = Literal["post-edit", "stop"]
IssueKind = Literal["missing", "duplicate", "possible_overlap"]

SCOPES: tuple[Scope, Scope] = ("project", "global")
STATIC_INSPECTION_NOTE = (
    "Static configuration inspection only; runtime hook execution is not verified."
)


class AgentSpec(BaseModel):
    name: str
    label: str
    relative_path: str
    events: tuple[str, ...]
    nested: bool
    cross_scope_possible_overlap: bool = False


AGENT_SPECS: tuple[AgentSpec, ...] = (
    AgentSpec(
        name="claude-code",
        label="Claude Code",
        relative_path=".claude/settings.json",
        events=("PostToolUse", "Stop"),
        nested=True,
    ),
    AgentSpec(
        name="codex",
        label="Codex",
        relative_path=".codex/hooks.json",
        events=("PostToolUse", "Stop"),
        nested=True,
    ),
    AgentSpec(
        name="cursor",
        label="Cursor",
        relative_path=".cursor/hooks.json",
        events=("afterFileEdit", "stop"),
        nested=False,
    ),
    AgentSpec(
        name="gemini-cli",
        label="Gemini CLI",
        relative_path=".gemini/settings.json",
        events=("AfterTool", "AfterAgent"),
        nested=True,
        cross_scope_possible_overlap=True,
    ),
)


class ProjectHookStatus(BaseModel):
    root: str
    config_file: str | None
    state: ProjectHookState
    personal_rules: bool
    detail: str


class ConfigFileStatus(BaseModel):
    scope: Scope
    path: str
    state: FileState
    error: str | None = None


class HookRegistration(BaseModel):
    scope: Scope
    path: str
    event: str
    matcher: str | None = None
    action: HookAction


class RegistrationIssue(BaseModel):
    kind: IssueKind
    event: str
    scopes: list[Scope]
    detail: str


class AgentHookStatus(BaseModel):
    agent: str
    label: str
    files: list[ConfigFileStatus]
    registrations: list[HookRegistration]
    issues: list[RegistrationIssue]


class HookStatusReport(BaseModel):
    verification: Literal["static_config_only"] = "static_config_only"
    note: str = STATIC_INSPECTION_NOTE
    project_hooks: ProjectHookStatus
    agents: list[AgentHookStatus]


def split_command_tokens(command: str) -> list[str]:
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def match_rulepack_hook(command: str) -> HookAction | None:
    tokens = split_command_tokens(command)
    for index, token in enumerate(tokens[:-2]):
        name = Path(token).name.lower().removesuffix(".exe")
        if name == "rulepack" and tokens[index + 1] == "hook":
            action = tokens[index + 2]
            if action == "post-edit":
                return "post-edit"
            if action == "stop":
                return "stop"
    return None


def parse_hooks_object(
    raw: str,
) -> tuple[FileState, dict[str, object] | None, str | None]:
    try:
        parsed: object = json.loads(raw)
    except json.JSONDecodeError:
        return "unreadable", None, "invalid JSON"
    if not isinstance(parsed, dict):
        return "unreadable", None, "expected a JSON object"
    hooks = parsed.get("hooks")
    if hooks is None:
        return "present", {}, None
    if not isinstance(hooks, dict):
        return "unreadable", None, "expected 'hooks' to be a JSON object"
    return "present", hooks, None


def read_hooks_section(
    path: Path,
) -> tuple[FileState, dict[str, object] | None, str | None]:
    if not path.exists():
        return "missing", None, None
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return "unreadable", None, error.__class__.__name__
    return parse_hooks_object(raw)


def iter_nested_handlers(
    entry: dict[str, object],
) -> Iterable[tuple[str | None, dict[str, object]]]:
    matcher_raw = entry.get("matcher")
    matcher = matcher_raw if isinstance(matcher_raw, str) else None
    handlers = entry.get("hooks")
    if not isinstance(handlers, list):
        return
    for handler in handlers:
        if isinstance(handler, dict):
            yield matcher, handler


def extract_event_registrations(
    *,
    entries: object,
    nested: bool,
    scope: Scope,
    path: str,
    event: str,
) -> list[HookRegistration]:
    if not isinstance(entries, list):
        return []
    registrations: list[HookRegistration] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        pairs = iter_nested_handlers(entry) if nested else [(None, entry)]
        for matcher, handler in pairs:
            command = handler.get("command")
            action = match_rulepack_hook(command) if isinstance(command, str) else None
            if action is not None:
                registrations.append(
                    HookRegistration(
                        scope=scope,
                        path=path,
                        event=event,
                        matcher=matcher,
                        action=action,
                    )
                )
    return registrations


def find_event_issues(
    *,
    spec: AgentSpec,
    event: str,
    registrations: list[HookRegistration],
) -> list[RegistrationIssue]:
    if not registrations:
        return [
            RegistrationIssue(
                kind="missing",
                event=event,
                scopes=[],
                detail="not registered in project or global settings",
            )
        ]
    by_scope: dict[Scope, list[HookRegistration]] = {
        scope: [item for item in registrations if item.scope == scope]
        for scope in SCOPES
    }
    issues: list[RegistrationIssue] = []
    for scope in SCOPES:
        count = len(by_scope[scope])
        if count > 1:
            issues.append(
                RegistrationIssue(
                    kind="duplicate",
                    event=event,
                    scopes=[scope],
                    detail=f"{count} registrations in {scope} settings",
                )
            )
    if by_scope["project"] and by_scope["global"]:
        if spec.cross_scope_possible_overlap:
            issues.append(
                RegistrationIssue(
                    kind="possible_overlap",
                    event=event,
                    scopes=["project", "global"],
                    detail=(
                        "registered in both project and global settings; "
                        "possible overlap, duplicate delivery not verified"
                    ),
                )
            )
        else:
            issues.append(
                RegistrationIssue(
                    kind="duplicate",
                    event=event,
                    scopes=["project", "global"],
                    detail="registered in both project and global settings",
                )
            )
    return issues


def inspect_agent(
    *, spec: AgentSpec, project_root: Path, home: Path
) -> AgentHookStatus:
    scoped_paths: tuple[tuple[Scope, Path], ...] = (
        ("project", project_root / spec.relative_path),
        ("global", home / spec.relative_path),
    )
    files: list[ConfigFileStatus] = []
    registrations: list[HookRegistration] = []
    for scope, path in scoped_paths:
        state, hooks, error = read_hooks_section(path)
        path_text = str(path)
        files.append(
            ConfigFileStatus(scope=scope, path=path_text, state=state, error=error)
        )
        if hooks is not None:
            for event in spec.events:
                registrations.extend(
                    extract_event_registrations(
                        entries=hooks.get(event),
                        nested=spec.nested,
                        scope=scope,
                        path=path_text,
                        event=event,
                    )
                )
    issues = [
        issue
        for event in spec.events
        for issue in find_event_issues(
            spec=spec,
            event=event,
            registrations=[item for item in registrations if item.event == event],
        )
    ]
    return AgentHookStatus(
        agent=spec.name,
        label=spec.label,
        files=files,
        registrations=registrations,
        issues=issues,
    )


def inspect_project_hooks(start: Path) -> tuple[Path, ProjectHookStatus]:
    resolved_start = start.resolve()
    git_root = find_git_root(resolved_start)
    config_file = find_config_path(resolved_start, git_root)
    config_file_text = str(config_file) if config_file else None
    fallback_root = config_file.parent if config_file else (git_root or resolved_start)
    personal_rules = bool(find_user_rules())
    try:
        config = resolve_config(start=resolved_start)
    except (ConfigError, OSError) as error:
        return (
            fallback_root,
            ProjectHookStatus(
                root=str(fallback_root),
                config_file=config_file_text,
                state="unreadable",
                personal_rules=personal_rules,
                detail=(
                    f"could not read project configuration ({error.__class__.__name__})"
                ),
            ),
        )
    if config.file:
        return (
            config.root,
            ProjectHookStatus(
                root=str(config.root),
                config_file=config_file_text,
                state="enabled",
                personal_rules=personal_rules,
                detail="enabled via .rulepack.toml",
            ),
        )
    if personal_rules:
        return (
            config.root,
            ProjectHookStatus(
                root=str(config.root),
                config_file=None,
                state="enabled",
                personal_rules=True,
                detail="enabled via personal rules (no .rulepack.toml)",
            ),
        )
    return (
        config.root,
        ProjectHookStatus(
            root=str(config.root),
            config_file=None,
            state="inactive",
            personal_rules=False,
            detail="no .rulepack.toml or personal rules",
        ),
    )


def inspect_hook_status(
    *, start: Path | None = None, home: Path | None = None
) -> HookStatusReport:
    project_root, project_hooks = inspect_project_hooks(start or Path.cwd())
    resolved_home = (home or Path.home()).resolve()
    agents = [
        inspect_agent(spec=spec, project_root=project_root, home=resolved_home)
        for spec in AGENT_SPECS
    ]
    return HookStatusReport(project_hooks=project_hooks, agents=agents)


def format_file_status(file_status: ConfigFileStatus) -> str:
    state = (
        f"{file_status.state}: {file_status.error}"
        if file_status.error
        else file_status.state
    )
    return f"  [{file_status.scope}] {file_status.path} ({state})"


def format_registration(registration: HookRegistration) -> str:
    matcher = (
        json.dumps(registration.matcher)
        if registration.matcher is not None
        else "(none)"
    )
    return (
        f"    - [{registration.scope}] {registration.event} "
        f"matcher={matcher} -> rulepack hook {registration.action} "
        f"({registration.path})"
    )


def format_status_report(report: HookStatusReport) -> str:
    project = report.project_hooks
    config_note = f" ({project.config_file})" if project.config_file else ""
    lines = [
        f"Inspection: {report.note}",
        f"Project root: {project.root}",
        f"Project hooks: {project.state} - {project.detail}{config_note}",
    ]
    for agent in report.agents:
        lines.extend(("", f"{agent.label}:"))
        lines.extend(format_file_status(item) for item in agent.files)
        if agent.registrations:
            lines.append("  Registrations:")
            lines.extend(format_registration(item) for item in agent.registrations)
        else:
            lines.append("  Registrations: (none)")
        if agent.issues:
            lines.append("  Issues:")
            lines.extend(
                f"    - {issue.kind}: {issue.event} ({issue.detail})"
                for issue in agent.issues
            )
    return "\n".join(lines) + "\n"
