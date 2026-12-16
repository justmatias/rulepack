from pathlib import Path

from pydantic import Field

from rulepack.config import (
    ConfigError,
    PackOverrides,
    PackReference,
    ResolvedConfig,
    StrictModel,
)
from rulepack.sgconfig import RuleDocument

from .lock import Lock
from .sources import Pack, load_packs


class PackCheck(StrictModel):
    pack: str = Field(description="The source and pack name that provide this check.")
    document: RuleDocument = Field(description="The original check definition.")
    source_root: Path = Field(
        description="Root directory of the source providing this check."
    )
    test_directories: tuple[Path, ...] = Field(
        description="Directories containing the source's rule tests."
    )
    commit: str | None = Field(
        description="The pinned commit, or None for a path source."
    )


def collect_pack_checks(
    packs: list[Pack], overrides: PackOverrides
) -> dict[str, PackCheck]:
    """Every pack check by id; one id in two packs is an error."""
    checks: dict[str, PackCheck] = {}
    for pack in packs:
        qualified = pack.reference.qualified
        for check_id, document in pack.checks.items():
            if check_id in checks:
                raise ConfigError(
                    f"check {check_id!r} is in pack {checks[check_id].pack!r} "
                    f"and in pack {qualified!r}; select only one of them"
                )
            checks[check_id] = PackCheck(
                pack=qualified,
                document=document,
                source_root=pack.source_root,
                test_directories=pack.test_directories,
                commit=pack.commit,
            )
    if unknown := (set(overrides.disable) | overrides.severity.keys()) - checks.keys():
        raise ConfigError(
            f"pack_overrides: unknown checks: {', '.join(sorted(unknown))}"
        )
    return checks


def load_proposed_packs(
    config: ResolvedConfig, lock: Lock
) -> dict[PackReference, Pack]:
    packs = load_packs(config, lock)
    collect_pack_checks(packs, config.values.pack_overrides)
    return {pack.reference: pack for pack in packs}
