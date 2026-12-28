from collections import Counter

from pydantic import Field

from rulepack.config import ConfigError, ResolvedConfig
from rulepack.engine import EngineError, run_inspection
from rulepack.packs import CommitHash
from rulepack.utils import StrictModel, format_relative_posix

from .merged_sgconfig import open_lint_sgconfig

SKIPPED_DURING_DISCOVERY = "skipped during ast-grep rule discovery"


class RuleDescription(StrictModel):
    id: str
    origin: str = Field(
        description="Rule file of a project check, else `<source>/<pack>`."
    )
    commit: CommitHash | None = Field(
        default=None, description="The pack's pinned commit; None without one."
    )
    severity: str | None = Field(
        default=None, description="The severity it runs at; None when inactive."
    )
    reason: str | None = Field(
        default=None, description="Why the rule is inactive; None when it runs."
    )


def find_off_reason(body: dict[object, object]) -> str | None:
    """Why the rule body turns itself off, or None when it does not."""
    return "disabled by severity: off" if body.get("severity") == "off" else None


def settle_rule(
    *, rule: RuleDescription, severity: str | None, ambiguous: bool
) -> RuleDescription:
    """Settle a rule from the severity ast-grep reported for its ID."""
    reason = rule.reason
    if reason is None:
        if severity is None:
            reason = SKIPPED_DURING_DISCOVERY
        elif ambiguous:
            reason = f"ambiguous origin for the active {severity} rule"
    return rule.model_copy(
        update={"severity": severity if reason is None else None, "reason": reason}
    )


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    with open_lint_sgconfig(config=config) as (sgconfig, selection):
        severities = (
            run_inspection(root=config.root, sgconfig=sgconfig, enable_all=False)
            if sgconfig
            else {}
        )
    if isinstance(severities, EngineError):
        raise ConfigError("\n".join(severities.messages))
    rules = [
        RuleDescription(
            id=document.id,
            origin=format_relative_posix(
                path=path, root=config.root, native_outside=True
            ),
            reason=find_off_reason(document.body)
            if document.id in selection.local_ids
            else SKIPPED_DURING_DISCOVERY,
        )
        for path, document in selection.project_checks
    ]
    rules.extend(
        RuleDescription(
            id=check_id,
            origin=check.pack,
            commit=check.commit,
            reason=selection.exclusions.get(check_id)
            or find_off_reason(selection.build_pack_check_body(check_id)),
        )
        for check_id, check in selection.checks.items()
    )
    active_ids = Counter(rule.id for rule in rules if rule.reason is None)
    settled = [
        settle_rule(
            rule=rule,
            severity=severities.get(rule.id),
            ambiguous=active_ids[rule.id] > 1,
        )
        for rule in rules
    ]
    return sorted(
        settled, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )
