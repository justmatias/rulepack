import json
import shlex
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from rulepack.config import ConfigError, find_git_root
from rulepack.utils import write_text_atomically

SHELL_OPERATORS = ("&&", "||", ";", "|", "\n", "`", "$(")
RULEPACK_EXECUTABLES = frozenset({"rulepack", "rulepack.exe"})
HOOK_EVENTS = frozenset({"post-edit", "stop"})


class HookAgent(StrEnum):
    CLAUDE_CODE = "claude-code"
    CODEX = "codex"
    CURSOR = "cursor"
    GEMINI = "gemini"


class AgentHookSpec(BaseModel, frozen=True):
    relative_path: tuple[str, ...]
    events: tuple[str, ...]
    grouped: bool


class RemovedHook(BaseModel, frozen=True):
    event: str
    command: str


class UninstallResult(BaseModel, frozen=True):
    agent: HookAgent
    path: Path
    removed: list[RemovedHook]
    changed: bool
    dry_run: bool


AGENT_SPECS: dict[HookAgent, AgentHookSpec] = {
    HookAgent.CLAUDE_CODE: AgentHookSpec(
        relative_path=(".claude", "settings.json"),
        events=("PostToolUse", "Stop"),
        grouped=True,
    ),
    HookAgent.CODEX: AgentHookSpec(
        relative_path=(".codex", "hooks.json"),
        events=("PostToolUse", "Stop"),
        grouped=True,
    ),
    HookAgent.CURSOR: AgentHookSpec(
        relative_path=(".cursor", "hooks.json"),
        events=("afterFileEdit", "stop"),
        grouped=False,
    ),
    HookAgent.GEMINI: AgentHookSpec(
        relative_path=(".gemini", "settings.json"),
        events=("AfterTool", "AfterAgent"),
        grouped=True,
    ),
}


def resolve_agent_config_path(
    *, agent: HookAgent, global_scope: bool, start: Path | None = None
) -> Path:
    spec = AGENT_SPECS[agent]
    if global_scope:
        base = Path.home()
    else:
        working_directory = (start or Path.cwd()).resolve()
        base = find_git_root(working_directory) or working_directory
    return base.joinpath(*spec.relative_path)


def unquote_token(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in {"'", '"'}:
        return token[1:-1]
    return token


def is_rulepack_hook_command(command: str, *, path: Path) -> bool:
    """True when `command` is a direct `rulepack hook <event>` invocation."""
    if any(operator in command for operator in SHELL_OPERATORS):
        return False
    try:
        tokens = [unquote_token(token) for token in shlex.split(command, posix=False)]
    except ValueError as error:
        if "rulepack" in command.lower():
            raise ConfigError(
                f"ambiguous hook command in {path}: cannot parse {command!r}; "
                "edit the file manually before running 'rulepack hook uninstall'"
            ) from error
        return False
    if len(tokens) < 3:
        return False
    executable = Path(tokens[0].replace("\\", "/")).name.lower()
    return (
        executable in RULEPACK_EXECUTABLES
        and tokens[1] == "hook"
        and tokens[2] in HOOK_EVENTS
    )


def match_rulepack_command(
    *, entry: object, path: Path, event: str, grouped: bool
) -> str | None:
    if not isinstance(entry, dict):
        raise ConfigError(
            f"invalid hook entry under '{event}' in {path}: expected an object; "
            "fix the file before running 'rulepack hook uninstall'"
        )
    if not grouped and "hooks" in entry:
        raise ConfigError(
            f"ambiguous hook entry under '{event}' in {path}: nested 'hooks' list "
            "is not supported for this agent; edit the file manually"
        )
    entry_type = entry.get("type")
    if entry_type is not None and entry_type != "command":
        return None
    if "command" not in entry:
        return None
    command = entry["command"]
    if not isinstance(command, str):
        raise ConfigError(
            f"invalid hook command under '{event}' in {path}: expected a string; "
            "fix the file before running 'rulepack hook uninstall'"
        )
    return command if is_rulepack_hook_command(command, path=path) else None


def filter_grouped_event(
    *, entries: list[object], path: Path, event: str
) -> tuple[list[object], list[RemovedHook]]:
    kept_groups: list[object] = []
    removed: list[RemovedHook] = []
    for group in entries:
        if not isinstance(group, dict):
            raise ConfigError(
                f"invalid hook group under '{event}' in {path}: expected an object; "
                "fix the file before running 'rulepack hook uninstall'"
            )
        if "hooks" not in group:
            if "command" in group:
                raise ConfigError(
                    f"ambiguous hook entry under '{event}' in {path}: expected a "
                    "hook group with a 'hooks' list; edit the file manually"
                )
            kept_groups.append(group)
            continue
        handlers = group["hooks"]
        if not isinstance(handlers, list):
            raise ConfigError(
                f"invalid 'hooks' field under '{event}' in {path}: expected a list; "
                "fix the file before running 'rulepack hook uninstall'"
            )
        kept_handlers: list[object] = []
        removed_here: list[RemovedHook] = []
        for handler in handlers:
            matched = match_rulepack_command(
                entry=handler, path=path, event=event, grouped=True
            )
            if matched is not None:
                removed_here.append(RemovedHook(event=event, command=matched))
            else:
                kept_handlers.append(handler)
        if not removed_here:
            kept_groups.append(group)
        else:
            removed.extend(removed_here)
            if kept_handlers:
                kept_groups.append({**group, "hooks": kept_handlers})
    return kept_groups, removed


def filter_flat_event(
    *, entries: list[object], path: Path, event: str
) -> tuple[list[object], list[RemovedHook]]:
    kept: list[object] = []
    removed: list[RemovedHook] = []
    for entry in entries:
        matched = match_rulepack_command(
            entry=entry, path=path, event=event, grouped=False
        )
        if matched is not None:
            removed.append(RemovedHook(event=event, command=matched))
        else:
            kept.append(entry)
    return kept, removed


def load_agent_config(path: Path) -> dict[str, object]:
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(
            f"cannot read {path}: {error}; fix the file before running "
            "'rulepack hook uninstall'"
        ) from error
    if not isinstance(data, dict):
        raise ConfigError(
            f"invalid config in {path}: expected a JSON object; "
            "fix the file before running 'rulepack hook uninstall'"
        )
    return data


def remove_hooks_from_section(
    *, hooks: dict[str, object], spec: AgentHookSpec, path: Path
) -> tuple[dict[str, object], list[RemovedHook]]:
    updated_hooks: dict[str, object] = dict(hooks)
    removed: list[RemovedHook] = []
    for event in spec.events:
        if event not in updated_hooks:
            continue
        entries = updated_hooks[event]
        if not isinstance(entries, list):
            raise ConfigError(
                f"invalid '{event}' hooks in {path}: expected a JSON list; "
                "fix the file before running 'rulepack hook uninstall'"
            )
        kept, event_removed = (
            filter_grouped_event(entries=entries, path=path, event=event)
            if spec.grouped
            else filter_flat_event(entries=entries, path=path, event=event)
        )
        if event_removed:
            removed.extend(event_removed)
            if kept:
                updated_hooks[event] = kept
            else:
                del updated_hooks[event]
    return updated_hooks, removed


def uninstall_agent_hooks(
    *,
    agent: HookAgent,
    global_scope: bool,
    dry_run: bool,
    start: Path | None = None,
) -> UninstallResult:
    target = resolve_agent_config_path(
        agent=agent, global_scope=global_scope, start=start
    )
    if not target.exists():
        return UninstallResult(
            agent=agent, path=target, removed=[], changed=False, dry_run=dry_run
        )
    data = load_agent_config(target)
    if "hooks" not in data:
        return UninstallResult(
            agent=agent, path=target, removed=[], changed=False, dry_run=dry_run
        )
    hooks = data["hooks"]
    if not isinstance(hooks, dict):
        raise ConfigError(
            f"invalid 'hooks' section in {target}: expected a JSON object; "
            "fix the file before running 'rulepack hook uninstall'"
        )
    updated_hooks, removed = remove_hooks_from_section(
        hooks=hooks, spec=AGENT_SPECS[agent], path=target
    )
    if not removed:
        return UninstallResult(
            agent=agent, path=target, removed=[], changed=False, dry_run=dry_run
        )
    updated_data = dict(data)
    if updated_hooks:
        updated_data["hooks"] = updated_hooks
    else:
        del updated_data["hooks"]
    if not dry_run:
        write_text_atomically(
            path=target, text=json.dumps(updated_data, indent=2) + "\n"
        )
    return UninstallResult(
        agent=agent, path=target, removed=removed, changed=True, dry_run=dry_run
    )


def format_uninstall_result(result: UninstallResult, *, cwd: Path) -> str:
    try:
        display_path = result.path.relative_to(cwd.resolve()).as_posix()
    except ValueError:
        display_path = str(result.path)
    if not result.removed:
        return f"No rulepack hook entries found in {display_path}.\n"
    count = len(result.removed)
    noun = "entry" if count == 1 else "entries"
    verb = "Would remove" if result.dry_run else "Removed"
    lines = [
        f"{verb} {count} rulepack hook {noun} from {display_path}:",
        *(f"  - {item.event}: {item.command}" for item in result.removed),
    ]
    return "\n".join(lines) + "\n"
