import re
import shutil
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from pydantic import Field

from rulepack.config import ConfigError, find_user_rules, resolve_config
from rulepack.utils import StrictModel, find_git_root, format_relative_posix

from .discovery import HookFile, HookRegistration, discover_hook_files
from .harnesses import HarnessSetup

HOOKS_GUIDE = "https://rulepack.vercel.app/agent-hooks/"
MATCH_ALL = {"", "*"}


class DoctorCheck(StrictModel):
    status: Literal["pass", "fail", "manual"] = Field(
        description="pass and fail are verified; manual needs the user to confirm."
    )
    subject: str = Field(description="What the check is about.")
    message: str = Field(description="The result, with a fix for a failure.")


def diagnose_project(directory: Path) -> DoctorCheck:
    """Whether hooks scan anything when the agent works in this directory."""
    subject = "project"
    try:
        config = resolve_config(start=directory)
    except ConfigError as error:
        return DoctorCheck(status="fail", subject=subject, message=str(error))
    user_rules = find_user_rules()
    if config.file is None and user_rules is None:
        return DoctorCheck(
            status="fail",
            subject=subject,
            message="No .rulepack.toml or personal rules, so hooks exit without"
            " scanning. Run `rulepack init`.",
        )
    sources = [str(path) for path in (config.file, user_rules) if path is not None]
    return DoctorCheck(
        status="pass",
        subject=subject,
        message="Hooks scan with " + " and ".join(sources) + ".",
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
    *, harness: HarnessSetup, registration: HookRegistration
) -> Iterator[str]:
    rulepack = registration.rulepack
    if shutil.which(rulepack.executable) is None:
        yield (
            f"{rulepack.executable!r} is not on this shell's PATH. Install rulepack"
            " where the agent can run it, or use an absolute path."
        )
    expected = harness.events.get(rulepack.event)
    if expected is None:
        yield (
            f"`rulepack hook {rulepack.event}` is not a hook event."
            " Use post-edit or stop."
        )
        return
    if registration.harness_event != expected:
        yield (
            f"{harness.name} runs `rulepack hook {rulepack.event}` on"
            f" {registration.harness_event}. Register it under {expected}."
        )
    elif rulepack.event == "post-edit" and (
        problem := find_matcher_problem(harness=harness, registration=registration)
    ):
        yield problem


def format_hook_location(*, path: Path, project: Path, home: Path) -> str:
    if path.is_relative_to(project):
        return format_relative_posix(path=path, root=project)
    return f"~/{path.relative_to(home).as_posix()}"


def format_duplicate_places(places: list[tuple[str, str]]) -> str:
    """Join (location, command) pairs, counting the ones that read the same."""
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
    *, harness: HarnessSetup, hook_files: list[HookFile], project: Path, home: Path
) -> Iterator[str]:
    """Rulepack events the harness's files register twice, or leave out."""
    places: dict[str, list[tuple[str, str]]] = {event: [] for event in harness.events}
    unreadable = False
    for hook_file in hook_files:
        if hook_file.harness.name != harness.name:
            continue
        unreadable = unreadable or hook_file.error is not None
        location = format_hook_location(path=hook_file.path, project=project, home=home)
        for registration in hook_file.registrations:
            if registration.rulepack.event in places:
                hook_set = registration.hook_set
                words = (
                    location,
                    None if hook_set is None else f"set {hook_set!r}",
                    registration.harness_event,
                )
                places[registration.rulepack.event].append((
                    " ".join(word for word in words if word),
                    registration.command,
                ))
    if not any(places.values()):
        return
    for event, found in places.items():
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
    *, hook_file: HookFile, project: Path, home: Path
) -> Iterator[DoctorCheck]:
    harness = hook_file.harness
    location = format_hook_location(path=hook_file.path, project=project, home=home)
    if hook_file.error is not None:
        yield DoctorCheck(
            status="fail",
            subject=f"{harness.name} {location}",
            message=f"Cannot read hooks: {hook_file.error}",
        )
        return
    for registration in hook_file.registrations:
        subject = f"{harness.name} {location} {registration.harness_event}"
        problems = list(
            find_registration_problems(harness=harness, registration=registration)
        )
        yield from (
            DoctorCheck(status="fail", subject=subject, message=problem)
            for problem in problems
        )
        if not problems:
            yield DoctorCheck(
                status="pass", subject=subject, message=f"`{registration.command}`"
            )


def diagnose_hooks(*, directory: Path, home: Path) -> list[DoctorCheck]:
    """Check hook setup for an agent working in `directory`, without running it."""
    project = find_git_root(directory) or directory
    hook_files = discover_hook_files(project=project, home=home)
    checks = [diagnose_project(directory)]
    for hook_file in hook_files:
        checks.extend(
            diagnose_hook_file(hook_file=hook_file, project=project, home=home)
        )
    harnesses = {
        hook_file.harness.name: hook_file.harness
        for hook_file in hook_files
        if hook_file.registrations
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
        for problem in find_coverage_problems(
            harness=harness, hook_files=hook_files, project=project, home=home
        )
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
