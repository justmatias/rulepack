import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from rulepack.core.errors import ConfigError
from rulepack.core.models.hook import (
    DoctorCheck,
    HarnessSetup,
    HookEvent,
    HookFile,
    HookFileRead,
    HookRegistration,
    UnreadableHookFile,
)
from rulepack.core.ports import HookSetupDeps, ProjectStore

from .hook_files import collect_places, parse_hook_file
from .policy import list_scanning_events

HOOKS_GUIDE = "https://rulepack.vercel.app/agent-hooks/"
MATCH_ALL = {"", "*"}


def diagnose_project(
    directory: Path, *, projects: ProjectStore
) -> Iterator[DoctorCheck]:
    subject = "project"
    try:
        config = projects.resolve_config(start=directory)
    except ConfigError as error:
        yield DoctorCheck(status="fail", subject=subject, message=str(error))
        return
    user_rules = projects.find_user_rules()
    events = list_scanning_events(
        config_file=config.file, git_root=config.git_root, user_rules=user_rules
    )
    if not events:
        yield DoctorCheck(
            status="fail",
            subject=subject,
            message="No .rulepack.toml or personal rules, so hooks exit without"
            " scanning. Run `rulepack init`.",
        )
        return
    sources = [str(path) for path in (config.file, user_rules) if path is not None]
    yield DoctorCheck(
        status="pass",
        subject=subject,
        message="Hooks scan with " + " and ".join(sources) + ".",
    )
    if "stop" not in events:
        yield DoctorCheck(
            status="manual",
            subject=subject,
            message="Not a Git repository, so stop does not scan. Post-edit leaves"
            " warnings to stop by default; `rulepack hook post-edit --min-severity"
            " warning` reports them.",
        )


def find_matcher_problem(
    *, harness: HarnessSetup, registration: HookRegistration
) -> str | None:
    matcher = registration.matcher
    if matcher is None or matcher in MATCH_ALL:
        return None
    try:
        pattern = re.compile(matcher)
    except re.error as error:
        return f"Matcher {matcher!r} is not a valid regular expression: {error}."
    missed = [tool for tool in harness.edit_tools if not pattern.fullmatch(tool)]
    if not missed:
        return None
    return (
        f"Matcher {matcher!r} misses {', '.join(missed)}, so those edits are not"
        f" scanned. Use {harness.matcher!r}."
    )


def find_registration_problems(
    *, harness: HarnessSetup, registration: HookRegistration, deps: HookSetupDeps
) -> Iterator[str]:
    rulepack = registration.rulepack
    if not deps.is_executable_available(rulepack.executable):
        yield (
            f"{rulepack.executable!r} is not on this shell's PATH. Install rulepack"
            " where the agent can run it, or use an absolute path."
        )
    if rulepack.event not in harness.events:
        yield (
            f"`rulepack hook {rulepack.event}` is not a hook event."
            " Use post-edit or stop."
        )
        return
    expected = harness.events[rulepack.event]
    if registration.harness_event != expected:
        yield (
            f"{harness.name} runs `rulepack hook {rulepack.event}` on"
            f" {registration.harness_event}. Register it under {expected}."
        )
    elif rulepack.event == "post-edit" and (
        problem := find_matcher_problem(harness=harness, registration=registration)
    ):
        yield problem


def format_duplicate_places(places: list[tuple[str, str]]) -> str:
    commands_differ = len({command for _, command in places}) > 1
    labels = Counter(
        f"{location} (`{command}`)" if commands_differ else location
        for location, command in places
    )
    return ", ".join(
        label if count == 1 else f"{label} {count} times"
        for label, count in labels.items()
    )


def find_coverage_problems(
    *, harness: HarnessSetup, hook_files: list[HookFileRead]
) -> Iterator[str]:
    labelled: dict[HookEvent, list[tuple[str, str]]] = {}
    for event, places in collect_places(harness=harness, hook_files=hook_files).items():
        labelled[event] = []
        for location, registration in places:
            hook_set = registration.hook_set
            words = (
                location,
                None if hook_set is None else f"set {hook_set!r}",
                registration.harness_event,
            )
            label = " ".join(word for word in words if word)
            labelled[event].append((label, registration.command))
    unreadable = any(
        isinstance(hook_file, UnreadableHookFile)
        for hook_file in hook_files
        if hook_file.harness.name == harness.name
    )
    if not any(labelled.values()):
        return
    for event, found in labelled.items():
        # A file that cannot be read may be the one that registers the event.
        if not found and not unreadable:
            yield (
                f"`rulepack hook {event}` is not registered. Add it under"
                f" {harness.events[event]} unless you left it out on purpose."
            )
        elif len(found) > 1:
            yield (
                f"`rulepack hook {event}` is registered more than once:"
                f" {format_duplicate_places(found)}. It may run more than once, so"
                " keep one unless you meant to add the others."
            )


def diagnose_hook_file(
    *, hook_file: HookFileRead, deps: HookSetupDeps
) -> Iterator[DoctorCheck]:
    harness = hook_file.harness
    if isinstance(hook_file, UnreadableHookFile):
        yield DoctorCheck(
            status="fail",
            subject=f"{harness.name} {hook_file.location}",
            message=f"Cannot read hooks: {hook_file.error}",
        )
        return
    for registration in hook_file.registrations:
        subject = f"{harness.name} {hook_file.location} {registration.harness_event}"
        problems = list(
            find_registration_problems(
                harness=harness, registration=registration, deps=deps
            )
        )
        yield from (
            DoctorCheck(status="fail", subject=subject, message=problem)
            for problem in problems
        )
        if not problems:
            yield DoctorCheck(
                status="pass", subject=subject, message=f"`{registration.command}`"
            )


def diagnose_hooks(
    *, directory: Path, home: Path, deps: HookSetupDeps
) -> list[DoctorCheck]:
    project = deps.projects.locate(directory).git_root or directory
    hook_files = [
        parse_hook_file(raw=raw, project=project, home=home)
        for raw in deps.hook_files.discover_raw_hook_files(project=project, home=home)
    ]
    checks = list(diagnose_project(directory, projects=deps.projects))
    for hook_file in hook_files:
        checks.extend(diagnose_hook_file(hook_file=hook_file, deps=deps))
    harnesses = {
        hook_file.harness.name: hook_file.harness
        for hook_file in hook_files
        if isinstance(hook_file, HookFile) and hook_file.registrations
    }
    if not harnesses:
        checks.append(
            DoctorCheck(
                status="fail",
                subject="hooks",
                message="No agent hook file registers `rulepack hook`. See"
                f" {HOOKS_GUIDE} to add them.",
            )
        )
        return checks
    checks.extend(
        DoctorCheck(status="manual", subject=harness.name, message=problem)
        for harness in harnesses.values()
        for problem in find_coverage_problems(harness=harness, hook_files=hook_files)
    )
    checks.extend(
        DoctorCheck(status="manual", subject=harness.name, message=harness.manual_check)
        for harness in harnesses.values()
    )
    checks.append(
        DoctorCheck(
            status="manual",
            subject="delivery",
            message="Static checks cannot prove the agent receives findings, and an"
            " agent started outside this shell may use another PATH. Make an edit"
            " that breaks a check and confirm the agent reports it.",
        )
    )
    return checks
