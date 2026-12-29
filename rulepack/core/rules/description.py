from collections import Counter

from pydantic import Field

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import EngineError
from rulepack.core.models.rules import (
    ActiveRule,
    InactiveRule,
    PackCheck,
    RuleDescription,
    RuleIdentity,
)
from rulepack.core.ports import PhaseObserver, RuleEngine
from rulepack.core.shared import format_relative_posix

from .planning import open_lint_scanner

SKIPPED_DURING_DISCOVERY = "skipped during ast-grep rule discovery"


class RuleCandidate(RuleIdentity):
    """A rule before ast-grep's discovery settles whether it runs."""

    off_reason: str | None = Field(
        description="Why the rule is already inactive; None when it may run."
    )


def find_off_reason(body: dict[object, object]) -> str | None:
    """Why the rule body turns itself off, or None when it does not."""
    return "disabled by severity: off" if body.get("severity") == "off" else None


def settle_rule(
    *, candidate: RuleCandidate, severity: str | None, ambiguous: bool
) -> RuleDescription:
    """Settle a rule from the severity ast-grep reported for its ID."""
    identity = candidate.model_dump(include=set(RuleIdentity.model_fields))
    reason = candidate.off_reason
    if reason is None:
        if severity is None:
            reason = SKIPPED_DURING_DISCOVERY
        elif ambiguous:
            reason = f"ambiguous origin for the active {severity} rule"
        else:
            return ActiveRule(**identity, severity=severity)
    return InactiveRule(**identity, reason=reason)


def describe_rules(
    *,
    config: ResolvedConfig,
    checks: dict[str, PackCheck],
    engine: RuleEngine,
    observe_phase: PhaseObserver,
) -> list[RuleDescription]:
    scanner_context = open_lint_scanner(
        config=config,
        checks=checks,
        user_rules=None,
        engine=engine,
        observe_phase=observe_phase,
    )
    with scanner_context as (scanner, selection):
        severities = (
            scanner.inspect(root=config.root, enable_all=False)
            if scanner is not None
            else {}
        )
    if isinstance(severities, EngineError):
        raise ConfigError("\n".join(severities.messages))
    candidates = [
        RuleCandidate(
            id=document.id,
            origin=format_relative_posix(
                path=path, root=config.root, native_outside=True
            ),
            off_reason=find_off_reason(document.body)
            if document.id in selection.local_ids
            else SKIPPED_DURING_DISCOVERY,
        )
        for path, document in selection.project_checks
    ]
    candidates.extend(
        RuleCandidate(
            id=check_id,
            origin=check.pack,
            commit=check.commit,
            off_reason=selection.exclusions.get(check_id)
            or find_off_reason(selection.build_pack_check_body(check_id)),
        )
        for check_id, check in selection.checks.items()
    )
    active_ids = Counter(rule.id for rule in candidates if rule.off_reason is None)
    settled = [
        settle_rule(
            candidate=candidate,
            severity=severities.get(candidate.id),
            ambiguous=active_ids[candidate.id] > 1,
        )
        for candidate in candidates
    ]
    return sorted(
        settled, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )
