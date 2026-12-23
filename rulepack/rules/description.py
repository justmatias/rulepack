from collections import Counter

from pydantic import Field

from rulepack.config import ResolvedConfig
from rulepack.utils import StrictModel, format_relative_posix

from .inspection import inspect_rule_severities
from .merged_sgconfig import open_lint_sgconfig

SKIPPED_DURING_DISCOVERY = "skipped during ast-grep rule discovery"


class RuleDescription(StrictModel):
    id: str
    origin: str = Field(
        description="Rule file of a project check, else `<source>/<pack>`."
    )
    commit: str | None = Field(
        default=None, description="The pack's pinned commit; None without one."
    )
    severity: str | None = Field(
        default=None, description="The severity it runs at; None when inactive."
    )
    reason: str | None = Field(
        default=None, description="Why the rule is inactive; None when it runs."
    )


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    with open_lint_sgconfig(config=config) as opened:
        severities = (
            inspect_rule_severities(sgconfig=opened.path, root=config.root)
            if opened.path
            else {}
        )
    selection = opened.selection
    rules = [
        describe_rule(
            check_id=document.id,
            severity=document.body.get("severity"),
            origin=format_relative_posix(
                path=path, root=config.root, native_outside=True
            ),
            reason=None
            if document.id in selection.local_ids
            else SKIPPED_DURING_DISCOVERY,
        )
        for path, document in selection.project_checks
    ]
    rules.extend(
        describe_rule(
            check_id=check_id,
            severity=selection.build_pack_check_body(check_id).get("severity"),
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
