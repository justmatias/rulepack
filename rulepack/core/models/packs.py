from pathlib import Path

from pydantic import Field, field_validator

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource, PackName, PackReference
from rulepack.core.models.rules import PackCheck, RuleDocument
from rulepack.core.shared import CommitHash, StrictModel, redact_credentials

ALL_PACKS = "*"
LOCK_COMMAND = "run `rulepack packs lock`"


class ManifestPack(StrictModel):
    checks: list[str]


class Manifest(StrictModel):
    packs: dict[PackName, ManifestPack] = Field(default_factory=dict)
    private: list[str] = Field(
        default_factory=list, description="IDs of checks that no pack ships on purpose."
    )

    @field_validator("packs")
    @classmethod
    def reject_all_packs_name(
        cls, packs: dict[PackName, ManifestPack]
    ) -> dict[PackName, ManifestPack]:
        if ALL_PACKS in packs:
            raise ValueError(
                f"a pack cannot be named {ALL_PACKS!r}, "
                "which selects every pack of a source"
            )
        return packs


class BuiltPacks(StrictModel):
    checks: list[PackCheck] = Field(
        description="The checks of the packs that built, in reference then pack order."
    )
    errors: list[str]

    def require_valid(self) -> list[PackCheck]:
        if self.errors:
            raise ConfigError(self.errors[0])
        return self.checks


class SourceChecks(StrictModel):
    checks: dict[str, RuleDocument]
    test_directories: tuple[Path, ...]


class SourceCatalog(StrictModel):
    root: Path
    manifest: Manifest
    discovered: SourceChecks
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


class LockEntry(GitSource):
    commit: CommitHash = Field(
        description="Full ID of the commit the ref is pinned to.",
    )

    @property
    def pinned_commit(self) -> str:
        return self.commit

    def matches(self, source: GitSource) -> bool:
        return (self.git, self.ref) == (source.git, source.ref)


class Lock(StrictModel):
    sources: dict[str, LockEntry] = Field(default_factory=dict)

    def pin_for(self, name: str, source: GitSource) -> LockEntry:
        """The pin for `name`, valid only for the source's current git URL and ref."""
        entry = self.sources.get(name)
        if entry is None:
            raise ConfigError(f"source {name!r} is not in the lock; {LOCK_COMMAND}")
        if not entry.matches(source):
            raise ConfigError(
                f"source {name!r} changed since it was locked "
                f"({redact_credentials(entry.git)}@{entry.ref}); {LOCK_COMMAND}"
            )
        return entry


class SourceRefs(StrictModel):
    branches: set[str]
    tags: set[str]


class SourceUpgrade(StrictModel):
    name: str
    previous: LockEntry | GitSource = Field(
        description="Old lock entry, or the config's source if unlocked."
    )
    current: LockEntry
    previous_config_ref: str | None = Field(
        default=None, description="Old configured ref, if the config changed."
    )


class GitSourceDescription(StrictModel):
    git: str
    ref: str
    commit: CommitHash
    packs: dict[str, list[str]]

    @property
    def location(self) -> str:
        return f"{self.git}@{self.ref} ({self.commit})"


class PathSourceDescription(StrictModel):
    path: str
    packs: dict[str, list[str]]

    @property
    def location(self) -> str:
        return self.path


SourceDescription = GitSourceDescription | PathSourceDescription
