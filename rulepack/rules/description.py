from collections import Counter

import yaml

from rulepack.config import ConfigError, ResolvedConfig, StrictModel

from .inspection import inspect_rule_severities
from .merged_sgconfig import open_lint_sgconfig
from .selection import apply_pack_severity

SKIPPED_DURING_DISCOVERY = "skipped during ast-grep rule discovery"


class RuleDescription(StrictModel):
    id: str
    origin: str
    commit: str | None = None
    severity: str | None = None
    reason: str | None = None


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    try:
        with open_lint_sgconfig(config=config, include_tests=False) as opened:
            severities = (
                inspect_rule_severities(sgconfig=opened.path, root=config.root)
                if opened.path
                else {}
            )
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(str(error)) from error
    selection = opened.selection
    overrides = config.values.pack_overrides
    rules = [
        describe_rule(
            check_id=document.id,
            severity=document.body.get("severity"),
            origin=path.relative_to(config.root).as_posix()
            if path.is_relative_to(config.root)
            else str(path),
            reason=None
            if document.id in selection.local_ids
            else SKIPPED_DURING_DISCOVERY,
        )
        for path, document in selection.project_checks
    ]
    rules.extend(
        describe_rule(
            check_id=check_id,
            severity=apply_pack_severity(check.document, overrides).get("severity"),
            origin=check.pack,
            commit=check.commit,
            reason=selection.exclusions.get(check_id),
        )
        for check_id, check in selection.checks.items()
    )
    candidates = Counter(rule.id for rule in rules if rule.reason is None)
    for rule in rules:
        if rule.reason is None:
            severity = severities.get(rule.id)
            if severity is None:
                rule.reason = SKIPPED_DURING_DISCOVERY
            elif candidates[rule.id] > 1:
                rule.reason = f"ambiguous origin for the active {severity} rule"
            else:
                rule.severity = severity
    return sorted(
        rules, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )


def describe_rule(
    *,
    check_id: str,
    severity: object,
    origin: str,
    commit: str | None = None,
    reason: str | None = None,
) -> RuleDescription:
    if reason is None and severity == "off":
        reason = "disabled by severity: off"
    return RuleDescription(
        id=check_id,
        origin=origin,
        commit=commit,
        reason=reason,
    )
