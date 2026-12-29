from pathlib import Path

from pydantic import Field, field_validator

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource, PackName, PackReference
from rulepack.core.models.rules import PackCheck, RuleDocument
from rulepack.core.shared import CommitHash, StrictModel, redact_credentials

ALL_PACKS = "*"
LOCK_COMMAND = "run `rulepack packs lock`"


class ManifestPack(StrictModel):
    checks: list[str] = Field(description="IDs of the checks the pack ships.")


class Manifest(StrictModel):
    packs: dict[PackName, ManifestPack] = Field(
        default_factory=dict, description="The packs the source offers, by name."
    )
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
    errors: list[str] = Field(
        description="Why each pack that could not build failed, one message per pack."
    )

    def require_valid(self) -> list[PackCheck]:
        if self.errors:
            raise ConfigError(self.errors[0])
        return self.checks


class SourceChecks(StrictModel):
    checks: dict[str, RuleDocument] = Field(
        description="Every check in the source's rule folders, by ID."
    )
    test_directories: tuple[Path, ...] = Field(
        description="The source's rule test folders, resolved."
    )


class SourceCatalog(StrictModel):
    root: Path = Field(description="The folder the source is checked out at.")
    manifest: Manifest = Field(description="The source's parsed packs.toml.")
    discovered: SourceChecks = Field(
        description="The source's checks and rule test folders."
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


class LockEntry(GitSource):
    commit: CommitHash = Field(
        description="Full ID of the commit the ref is pinned to.",
    )

    @property
    def pinned_commit(self) -> str:
        return self.commit

    def matches(self, source: GitSource) -> bool:
        """Whether this pin was made for the source's current git URL and ref."""
        return (self.git, self.ref) == (source.git, source.ref)


class Lock(StrictModel):
    sources: dict[str, LockEntry] = Field(
        default_factory=dict, description="Pinned git sources, by source name."
    )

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
    branches: set[str] = Field(description="Short names of the source's branches.")
    tags: set[str] = Field(description="Short names of the source's tags.")


class SourceUpgrade(StrictModel):
    name: str = Field(description="Source name.")
    previous: LockEntry | GitSource = Field(
        description="Old lock entry, or the config's source if unlocked."
    )
    current: LockEntry = Field(description="New lock entry.")
    previous_config_ref: str | None = Field(
        default=None, description="Old configured ref, if the config changed."
    )


class GitSourceDescription(StrictModel):
    git: str = Field(description="Git URL or path.")
    ref: str = Field(description="Branch, tag or commit.")
    commit: CommitHash = Field(description="The locked commit.")
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )

    @property
    def location(self) -> str:
        return f"{self.git}@{self.ref} ({self.commit})"


class PathSourceDescription(StrictModel):
    path: str = Field(description="Source folder.")
    packs: dict[str, list[str]] = Field(
        description="Each pack's check ids, by pack name."
    )

    @property
    def location(self) -> str:
        return self.path


SourceDescription = GitSourceDescription | PathSourceDescription
