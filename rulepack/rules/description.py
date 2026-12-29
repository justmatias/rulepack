from collections import Counter

from pydantic import Field

from rulepack.config import ConfigError, ResolvedConfig
from rulepack.engine import EngineError, run_inspection
from rulepack.packs import CommitHash
from rulepack.utils import StrictModel, format_relative_posix

from .merged_sgconfig import open_lint_sgconfig

SKIPPED_DURING_DISCOVERY = "skipped during ast-grep rule discovery"


class RuleIdentity(StrictModel):
    id: str
    origin: str = Field(
        description="Rule file of a project check, else `<source>/<pack>`."
    )
    commit: CommitHash | None = Field(
        default=None, description="The pack's pinned commit; None without one."
    )


class ActiveRule(RuleIdentity):
    severity: str = Field(description="The severity it runs at; None when inactive.")
    reason: None = Field(
        default=None, description="Why the rule is inactive; None when it runs."
    )


class InactiveRule(RuleIdentity):
    severity: None = Field(
        default=None, description="The severity it runs at; None when inactive."
    )
    reason: str = Field(description="Why the rule is inactive; None when it runs.")


type RuleDescription = ActiveRule | InactiveRule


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


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    with open_lint_sgconfig(config=config) as (sgconfig, selection):
        severities = (
            run_inspection(root=config.root, sgconfig=sgconfig, enable_all=False)
            if sgconfig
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
