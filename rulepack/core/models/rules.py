from pathlib import Path
from typing import Self

from pydantic import Field

from rulepack.core.models.config import PackOverrides
from rulepack.core.shared import BoundaryModel, CommitHash, StrictModel


class RuleDocument(StrictModel):
    id: str = Field(strict=True, min_length=1)
    body: dict[object, object]


class RuleTestDocument(BoundaryModel):
    """The keys of a rule test document that rulepack reads."""

    id: str
    valid: list[str] | None = Field(
        default=None, description="Code the rule must not match."
    )
    invalid: list[str] | None = Field(
        default=None, description="Code the rule must match."
    )


class PackCheck(StrictModel):
    pack: str
    document: RuleDocument
    commit: CommitHash | None = Field(
        description="The pinned commit, or None for a path source."
    )


class RuleSelection(StrictModel):
    project_checks: list[tuple[Path, RuleDocument]]
    local_ids: set[str] = Field(
        description="The IDs of project checks that ast-grep loads, which take "
        "precedence over pack and personal rules."
    )
    checks: dict[str, PackCheck]
    exclusions: dict[str, str] = Field(
        description="Why each pack check that does not run is left out, by ID."
    )
    user_checks: list[list[RuleDocument]] = Field(
        description="The personal rules that run, by file. A rule whose ID a "
        "loaded project check or a selected pack check uses is left out."
    )
    overrides: PackOverrides

    @property
    def selected(self) -> set[str]:
        return self.checks.keys() - self.exclusions.keys()

    @classmethod
    def select(
        cls,
        *,
        project_checks: list[tuple[Path, RuleDocument]],
        local_ids: set[str],
        checks: dict[str, PackCheck],
        user_checks: list[list[RuleDocument]],
        overrides: PackOverrides,
    ) -> Self:
        """Apply precedence: project checks, then selected pack checks, then personal rules."""
        exclusions = {
            **dict.fromkeys(overrides.disable, "disabled by pack_overrides.disable"),
            **dict.fromkeys(local_ids & checks.keys(), "replaced by a project rule"),
        }
        taken_ids = local_ids | (checks.keys() - exclusions.keys())
        kept_user_checks = [
            [document for document in documents if document.id not in taken_ids]
            for documents in user_checks
        ]
        return cls(
            project_checks=project_checks,
            local_ids=local_ids,
            checks=checks,
            exclusions=exclusions,
            user_checks=[documents for documents in kept_user_checks if documents],
            overrides=overrides,
        )

    def build_pack_check_body(self, check_id: str) -> dict[object, object]:
        body = self.checks[check_id].document.body
        if check_id in self.overrides.severity:
            return {**body, "severity": self.overrides.severity[check_id]}
        return body


class RuleIdentity(StrictModel):
    id: str
    origin: str = Field(
        description="Rule file of a project check, else `<source>/<pack>`."
    )
    commit: CommitHash | None = Field(
        default=None, description="The pack's pinned commit; None without one."
    )


class ActiveRule(RuleIdentity):
    severity: str
    reason: None = Field(default=None, description="Always None for an active rule.")


class InactiveRule(RuleIdentity):
    severity: None = Field(
        default=None, description="Always None for an inactive rule."
    )
    reason: str


type RuleDescription = ActiveRule | InactiveRule
