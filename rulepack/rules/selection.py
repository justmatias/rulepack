from collections.abc import Iterator
from pathlib import Path
from typing import Self

from pydantic import Field

from rulepack.config import PackOverrides, StrictModel
from rulepack.packs import PackCheck
from rulepack.sgconfig import RuleDocument


class RuleSelection(StrictModel):
    """Which checks run, after project, pack and personal rules are combined."""

    project_checks: list[tuple[Path, RuleDocument]] = Field(
        description="Every check in the project's rule folders, with its file."
    )
    local_ids: set[str] = Field(
        description="The IDs of project checks that ast-grep loads, which take "
        "precedence over pack and personal rules."
    )
    checks: dict[str, PackCheck] = Field(
        description="Every check of the selected packs, by ID."
    )
    exclusions: dict[str, str] = Field(
        description="Why each pack check that does not run is left out, by ID."
    )
    user_checks: list[list[RuleDocument]] = Field(
        description="The personal rules that run, by file. A rule whose ID a "
        "loaded project check or a selected pack check uses is left out."
    )
    overrides: PackOverrides = Field(
        description="The project's changes to the pack checks."
    )

    @property
    def selected(self) -> set[str]:
        """The IDs of the pack checks that run."""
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

    def iter_active_documents(self) -> Iterator[RuleDocument]:
        """The loaded project checks, selected pack checks and personal rules."""
        yield from (
            document
            for _, document in self.project_checks
            if document.id in self.local_ids
        )
        yield from (self.checks[check_id].document for check_id in self.selected)
        for documents in self.user_checks:
            yield from documents

    def build_pack_check_body(self, check_id: str) -> dict[object, object]:
        """The pack check's YAML mapping, with the project's severity applied."""
        body = self.checks[check_id].document.body
        if check_id in self.overrides.severity:
            return {**body, "severity": self.overrides.severity[check_id]}
        return body
