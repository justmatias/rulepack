from rulepack.config import ConfigError
from rulepack.core.models.config import PackOverrides, PackReference, ResolvedConfig
from rulepack.core.models.packs import Lock
from rulepack.core.models.rules import PackCheck
from rulepack.core.ports import RuleEngine, SourceVcs

from .sources import read_lock, resolve_source


def load_pack_checks(
    *,
    config: ResolvedConfig,
    sources: SourceVcs,
    engine: RuleEngine,
    lock: Lock | None = None,
) -> dict[str, PackCheck]:
    """Every check of the selected packs, by ID, validated as one set.

    Takes the pins in `lock`, or in the lock file by default. Fetches a locked commit
    the cache does not hold, and refuses a pack the source cannot build.
    """
    by_source: dict[str, list[PackReference]] = {}
    for reference in dict.fromkeys(config.values.packs):
        if reference.source not in config.values.sources:
            raise ConfigError(
                f"pack {reference.qualified!r}: no source named {reference.source!r}"
            )
        by_source.setdefault(reference.source, []).append(reference)
    if not by_source:
        return collect_pack_checks([], config.values.pack_overrides)
    pins = read_lock(config.lock_file) if lock is None else lock
    checks: list[PackCheck] = []
    for source, references in by_source.items():
        resolved = resolve_source(
            name=source,
            source=config.values.sources[source],
            lock=pins,
            vcs=sources,
        )
        checks.extend(
            resolved
            .load_catalog(engine=engine)
            .build_packs(references=references)
            .require_valid()
        )
    return collect_pack_checks(checks, config.values.pack_overrides)


def collect_pack_checks(
    checks: list[PackCheck], overrides: PackOverrides
) -> dict[str, PackCheck]:
    """Every pack check by id; one id in two packs is an error."""
    by_id: dict[str, PackCheck] = {}
    for check in checks:
        check_id = check.document.id
        if check_id in by_id:
            raise ConfigError(
                f"check {check_id!r} is in pack {by_id[check_id].pack!r} "
                f"and in pack {check.pack!r}; select only one of them"
            )
        by_id[check_id] = check
    if unknown := (set(overrides.disable) | overrides.severity.keys()) - by_id.keys():
        raise ConfigError(
            f"pack_overrides: unknown checks: {', '.join(sorted(unknown))}"
        )
    return by_id
