from collections import Counter
from typing import Self

from pydantic import Field

from rulepack.config import ResolvedConfig
from rulepack.packs import CommitHash
from rulepack.utils import StrictModel, format_relative_posix

from .inspection import inspect_rule_severities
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


class RuleCandidate(StrictModel):
    id: str
    origin: str
    commit: CommitHash | None = None
    reason: str | None = Field(
        default=None,
        description="Why the rule is inactive, if known before severities apply.",
    )

    @classmethod
    def build(
        cls,
        *,
        check_id: str,
        severity: object,
        origin: str,
        commit: str | None = None,
        reason: str | None = None,
    ) -> Self:
        if reason is None and severity == "off":
            reason = "disabled by severity: off"
        return cls(id=check_id, origin=origin, commit=commit, reason=reason)

    def describe(self, *, severity: str | None, ambiguous: bool) -> RuleDescription:
        """Settle a rule from the severity ast-grep reported for its ID."""
        reason = self.reason
        if reason is None:
            if severity is None:
                reason = SKIPPED_DURING_DISCOVERY
            elif ambiguous:
                reason = f"ambiguous origin for the active {severity} rule"
        return RuleDescription(
            id=self.id,
            origin=self.origin,
            commit=self.commit,
            severity=severity if reason is None else None,
            reason=reason,
        )


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    with open_lint_sgconfig(config=config) as opened:
        severities = (
            inspect_rule_severities(sgconfig=opened.path, root=config.root)
            if opened.path
            else {}
        )
    selection = opened.selection
    candidates = [
        RuleCandidate.build(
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
    candidates.extend(
        RuleCandidate.build(
            check_id=check_id,
            severity=selection.build_pack_check_body(check_id).get("severity"),
            origin=check.pack,
            commit=check.commit,
            reason=selection.exclusions.get(check_id),
        )
        for check_id, check in selection.checks.items()
    )
    active_ids = Counter(
        candidate.id for candidate in candidates if candidate.reason is None
    )
    rules = [
        candidate.describe(
            severity=severities.get(candidate.id),
            ambiguous=active_ids[candidate.id] > 1,
        )
        for candidate in candidates
    ]
    return sorted(
        rules, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )
