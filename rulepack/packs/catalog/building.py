from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ConfigError,
    PackReference,
    StrictModel,
)
from rulepack.sgconfig import (
    RuleDocument,
)

from .discovery import SourceChecks, discover_source_checks
from .manifest import Manifest, load_manifest

ALL_PACKS = "*"


class Pack(StrictModel):
    reference: PackReference
    checks: dict[str, RuleDocument]
    commit: str | None = None


class BuiltPacks(StrictModel):
    packs: list[Pack] = Field(description="The packs that built, in reference order.")
    errors: list[str] = Field(
        description="Why each pack that could not build failed, one message per pack."
    )

    def require_valid(self) -> list[Pack]:
        if self.errors:
            raise ConfigError(self.errors[0])
        return self.packs


class SourceCatalog(StrictModel):
    manifest: Manifest
    discovered: SourceChecks

    def expand_references(self, references: list[PackReference]) -> list[PackReference]:
        """The references, with `<source>/*` standing for every pack in the manifest."""
        return list(
            dict.fromkeys(
                expanded
                for reference in references
                for expanded in (
                    [
                        PackReference(source=reference.source, name=name)
                        for name in self.manifest.packs
                    ]
                    if reference.name == ALL_PACKS
                    else [reference]
                )
            )
        )

    def build_pack(
        self, *, reference: PackReference, commit: str | None = None
    ) -> Pack:
        if reference.name not in self.manifest.packs:
            raise ConfigError(
                f"source {reference.source!r} has no pack {reference.name!r}"
            )
        checks: dict[str, RuleDocument] = {}
        for check_id in self.manifest.packs[reference.name].checks:
            if check_id in checks:
                raise ConfigError(
                    f"pack '{reference.qualified}' lists check {check_id!r} twice"
                )
            if check_id not in self.discovered.checks:
                raise ConfigError(
                    f"pack '{reference.qualified}' is missing check {check_id!r}"
                )
            checks[check_id] = self.discovered.checks[check_id]
        return Pack(
            reference=reference,
            checks=checks,
            commit=commit,
        )

    def build_packs(
        self,
        *,
        references: list[PackReference],
        commit: str | None = None,
    ) -> BuiltPacks:
        """Build each referenced pack, collecting the error of each one that fails."""
        packs: list[Pack] = []
        errors: list[str] = []
        for reference in self.expand_references(references):
            try:
                packs.append(self.build_pack(reference=reference, commit=commit))
            except ConfigError as error:
                errors.append(str(error))
        return BuiltPacks(packs=packs, errors=errors)


def load_source_catalog(root: Path) -> SourceCatalog:
    """The packs.toml and discovered checks of the source checked out at `root`."""
    return SourceCatalog(
        manifest=load_manifest(root), discovered=discover_source_checks(root)
    )
