import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from rulepack.config import ConfigError, ResolvedConfig, StrictModel
from rulepack.engine.run import ToolNotFoundError, find_tool, run_tool
from rulepack.lint.merged_sgconfig import (
    apply_pack_severity,
    collect_pack_checks,
    iter_local_checks,
    load_local_sgconfig,
    open_sgconfig,
    resolve_pack_exclusions,
)
from rulepack.packs.sources import load_packs
from rulepack.sgconfig import find_sgconfig


class RuleDescription(StrictModel):
    id: str
    origin: str
    commit: str | None = None
    severity: str | None = None
    reason: str | None = None


def inspect_rule_severities(sgconfig: Path, root: Path) -> dict[str, str]:
    try:
        executable = find_tool("ast-grep")
    except ToolNotFoundError as error:
        raise ConfigError(str(error)) from error
    with tempfile.TemporaryDirectory(prefix="rulepack-inspect-") as empty:
        result = run_tool(
            command=[
                executable,
                "scan",
                "-c",
                str(sgconfig),
                "--inspect",
                "entity",
                empty,
            ],
            root=root,
            capture_output=True,
        )
    if result.returncode:
        raise ConfigError(result.stderr.strip())
    severities = {}
    for line in result.stderr.splitlines():
        if line.startswith("sg: entity|rule|"):
            check_id, _, severity = line.removeprefix("sg: entity|rule|").rpartition(
                ": finalSeverity="
            )
            severities[check_id] = severity.lower()
    return severities


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    try:
        data = load_local_sgconfig(config, find_sgconfig(config.values.checks_dir))
        packs = load_packs(config)
        with open_sgconfig(config, packs, include_tests=False) as sgconfig:
            severities = (
                inspect_rule_severities(sgconfig, config.root) if sgconfig else {}
            )
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ConfigError(str(error)) from error
    rules = [
        describe_rule(
            document,
            path.relative_to(config.root).as_posix()
            if path.is_relative_to(config.root)
            else str(path),
        )
        for path, document in iter_local_checks(data, skip_unreadable=True)
    ]
    if packs:
        checks = collect_pack_checks(packs)
        overrides = config.values.pack_overrides
        exclusions = resolve_pack_exclusions(
            checks, {rule.id for rule in rules}, overrides
        )
        rules.extend(
            describe_rule(
                apply_pack_severity(check.document, overrides),
                check.pack,
                commit=check.commit,
                reason=exclusions.get(check_id),
            )
            for check_id, check in checks.items()
        )
    candidates = Counter(rule.id for rule in rules if rule.reason is None)
    for rule in rules:
        if rule.reason is None:
            severity = severities.get(rule.id)
            if severity is None:
                rule.reason = "skipped during ast-grep rule discovery"
            elif candidates[rule.id] > 1:
                rule.reason = f"ambiguous origin for the active {severity} rule"
            else:
                rule.severity = severity
    return sorted(
        rules, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )


def describe_rule(
    document: dict[str, Any],
    origin: str,
    *,
    commit: str | None = None,
    reason: str | None = None,
) -> RuleDescription:
    if reason is None and document.get("severity") == "off":
        reason = "disabled by severity: off"
    return RuleDescription(
        id=document["id"],
        origin=origin,
        commit=commit,
        reason=reason,
    )
