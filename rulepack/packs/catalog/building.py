from collections.abc import Generator
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field

from rulepack.config import ConfigError, PackReference
from rulepack.sgconfig import (
    RuleDocument,
    RuleTestDocument,
    list_rule_yaml,
    read_rule_test_documents,
)
from rulepack.utils import StrictModel

from .discovery import SourceChecks, discover_source_checks
from .manifest import Manifest, read_manifest, resolve_inside

ALL_PACKS = "*"
CommitHash = Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]


class PackCheck(StrictModel):
    pack: str = Field(description="The source and pack name that provide this check.")
    document: RuleDocument = Field(description="The original check definition.")
    commit: CommitHash | None = Field(
        description="The pinned commit, or None for a path source."
    )


class BuiltPacks(StrictModel):
    checks: list[PackCheck] = Field(
        description="The checks of the packs that built, in reference then pack order."
    )
    errors: list[str] = Field(
        description="Why each pack that could not build failed, one message per pack."
    )

    def require_valid(self) -> list[PackCheck]:
        if self.errors:
            raise ConfigError(self.errors[0])
        return self.checks


class SourceCatalog(StrictModel):
    root: Path = Field(description="The folder the source is checked out at.")
    manifest: Manifest = Field(description="The source's parsed packs.toml.")
    discovered: SourceChecks = Field(
        description="The source's checks, rule test folders and ast-grep config."
    )
    commit: CommitHash | None = Field(
        default=None, description="The pinned commit, or None for a path source."
    )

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

    def build_pack(self, *, reference: PackReference) -> list[PackCheck]:
        if reference.name not in self.manifest.packs:
            raise ConfigError(
                f"source {reference.source!r} has no pack {reference.name!r}"
            )
        checks: dict[str, PackCheck] = {}
        for check_id in self.manifest.packs[reference.name].checks:
            if check_id in checks:
                raise ConfigError(
                    f"pack {reference.qualified!r} lists check {check_id!r} twice"
                )
            if check_id not in self.discovered.checks:
                raise ConfigError(
                    f"pack {reference.qualified!r} is missing check {check_id!r}"
                )
            checks[check_id] = PackCheck(
                pack=reference.qualified,
                document=self.discovered.checks[check_id],
                commit=self.commit,
            )
        return list(checks.values())

    def build_packs(self, *, references: list[PackReference]) -> BuiltPacks:
        """Build each referenced pack, collecting the error of each one that fails."""
        checks: list[PackCheck] = []
        errors: list[str] = []
        for reference in self.expand_references(references):
            try:
                checks.extend(self.build_pack(reference=reference))
            except ConfigError as error:
                errors.append(str(error))
        return BuiltPacks(checks=checks, errors=errors)

    def read_rule_test_documents(self) -> Generator[RuleTestDocument, None, None]:
        """Each document of the source's rule tests, read from inside the source."""
        # A file under several test folders is read once.
        paths = dict.fromkeys(
            resolve_inside(root=self.root, relative=path, field_label="rule test")
            for directory in sorted(self.discovered.test_directories)
            for path in list_rule_yaml(directory)
        )
        for path in paths:
            yield from read_rule_test_documents(path)

    @classmethod
    def load(cls, root: Path, commit: CommitHash | None = None) -> Self:
        """The packs.toml and discovered checks of the source checked out at `root`."""
        return cls(
            root=root,
            manifest=read_manifest(root),
            discovered=discover_source_checks(root),
            commit=commit,
        )
