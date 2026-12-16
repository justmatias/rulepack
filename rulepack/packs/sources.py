from functools import cache
from pathlib import Path

from pydantic import Field, TypeAdapter, ValidationError

from rulepack.config import (
    CONFIG_FILE_NAME,
    ConfigError,
    GitSource,
    PackReference,
    PackSource,
    ProjectConfig,
    ResolvedConfig,
    StrictModel,
    read_toml,
)
from rulepack.sgconfig import (
    RuleDocument,
    Sgconfig,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)

from .fetch import fetch_clone, fetch_commit, read_commit_id
from .lock import Lock, LockEntry, read_lock
from .manifest import MANIFEST_FILE_NAME, Manifest, load_manifest, resolve_inside


class Pack(StrictModel):
    reference: PackReference
    checks: dict[str, RuleDocument]
    source_root: Path
    test_directories: tuple[Path, ...]
    commit: str | None = None


class SourceChecks(StrictModel):
    checks: dict[str, RuleDocument]
    source_root: Path
    test_directories: tuple[Path, ...]


def read_source_sgconfig(root: Path) -> Sgconfig:
    """The source's ast-grep config, found the way `rulepack lint` finds it there."""
    config_file = resolve_inside(
        root=root, relative=Path(CONFIG_FILE_NAME), field_label=CONFIG_FILE_NAME
    )
    settings = read_toml(config_file) if config_file.is_file() else {}
    try:
        configured = TypeAdapter(Path | None).validate_python(
            settings.get("checks_dir")
        )
    except ValidationError as error:
        raise ConfigError(f"{config_file}: invalid checks_dir path") from error
    checks_dir = resolve_inside(
        root=root,
        relative=configured or ProjectConfig().checks_dir,
        field_label="checks_dir",
    )
    checks = load_checks_root(
        checks_dir=checks_dir,
        configured="checks_dir" in settings,
        resolve_sgconfig=lambda path: resolve_inside(
            root=root, relative=path, field_label="sgconfig"
        ),
    )
    return checks.sgconfig or Sgconfig()


def discover_source_checks(root: Path) -> SourceChecks:
    sgconfig = read_source_sgconfig(root)
    test_directories = tuple(
        dict.fromkeys(
            resolve_inside(root=root, relative=directory, field_label="testDir")
            for directory in sgconfig.list_test_directories()
        )
    )
    files = dict.fromkeys(
        resolve_inside(root=root, relative=path, field_label="rule file")
        for directory in sgconfig.rule_directories
        for path in list_rule_yaml(
            resolve_inside(root=root, relative=directory, field_label="ruleDir")
        )
    )
    checks: dict[str, RuleDocument] = {}
    for path in files:
        for document in read_rule_documents(path):
            check_id = document.id
            if check_id in checks:
                raise ConfigError(f"{path}: duplicate check id {check_id!r}")
            checks[check_id] = document
    return SourceChecks(
        checks=checks, source_root=root, test_directories=test_directories
    )


class SourceCatalog(StrictModel):
    manifest: Manifest
    discovered: SourceChecks


def load_source_catalog(root: Path) -> SourceCatalog:
    """The packs.toml and discovered checks of the source checked out at `root`."""
    return SourceCatalog(
        manifest=load_manifest(root), discovered=discover_source_checks(root)
    )


class ResolvedSource(StrictModel):
    root: Path
    commit: str | None = None


def resolve_source(*, name: str, source: PackSource, lock: Lock) -> ResolvedSource:
    if not isinstance(source, GitSource):
        return ResolvedSource(root=source.path)
    entry = lock.pin_for(name, source)
    return ResolvedSource(
        root=fetch_commit(entry.git, entry.commit), commit=entry.commit
    )


def lock_sources(
    *,
    config: ResolvedConfig,
    update: set[str],
    previous: Lock,
    selected_only: bool = False,
    pins: dict[str, str] | None = None,
) -> Lock:
    """Pin every git source: keep unchanged pins, re-resolve the ones in `update`."""
    lock = Lock(sources=previous.sources.copy()) if selected_only else Lock()
    refresh = cache(fetch_clone)
    for name, source in sorted(config.values.sources.items()):
        if not isinstance(source, GitSource):
            continue
        if selected_only and name not in update:
            continue
        entry = previous.sources.get(name)
        if entry is None or not entry.matches(source) or name in update:
            entry = LockEntry(
                git=source.git,
                ref=source.ref,
                commit=pins[name]
                if pins is not None
                else read_commit_id(refresh(source.git), source.ref),
            )
        fetch_commit(entry.git, entry.commit)
        lock.sources[name] = entry
    return lock


def build_pack(
    *, reference: PackReference, catalog: SourceCatalog, commit: str | None = None
) -> Pack:
    if reference.name not in catalog.manifest.packs:
        raise ConfigError(f"source {reference.source!r} has no pack {reference.name!r}")
    checks: dict[str, RuleDocument] = {}
    for check_id in catalog.manifest.packs[reference.name].checks:
        if check_id in checks:
            raise ConfigError(
                f"pack '{reference.qualified}' lists check {check_id!r} twice"
            )
        if check_id not in catalog.discovered.checks:
            raise ConfigError(
                f"pack '{reference.qualified}' is missing check {check_id!r}"
            )
        checks[check_id] = catalog.discovered.checks[check_id]
    return Pack(
        reference=reference,
        checks=checks,
        source_root=catalog.discovered.source_root,
        test_directories=catalog.discovered.test_directories,
        commit=commit,
    )


ALL_PACKS = "*"


def expand_pack_references(
    references: list[PackReference], manifest: Manifest
) -> list[PackReference]:
    """The references, with `<source>/*` standing for every pack in the manifest."""
    return list(
        dict.fromkeys(
            expanded
            for reference in references
            for expanded in (
                [
                    PackReference(source=reference.source, name=name)
                    for name in manifest.packs
                ]
                if reference.name == ALL_PACKS
                else [reference]
            )
        )
    )


def group_selected_packs(config: ResolvedConfig) -> dict[str, list[PackReference]]:
    """The selected packs grouped by source, in config order."""
    by_source: dict[str, list[PackReference]] = {}
    for reference in dict.fromkeys(config.values.packs):
        if reference.source not in config.values.sources:
            raise ConfigError(
                f"pack {reference.qualified!r}: no source named {reference.source!r}"
            )
        by_source.setdefault(reference.source, []).append(reference)
    return by_source


class BuiltPacks(StrictModel):
    packs: list[Pack] = Field(description="The packs that built, in reference order.")
    errors: list[str] = Field(
        description="Why each pack that could not build failed, one message per pack."
    )


def build_packs(
    *,
    references: list[PackReference],
    catalog: SourceCatalog,
    commit: str | None = None,
) -> BuiltPacks:
    """Build each referenced pack, collecting the error of each one that fails."""
    packs: list[Pack] = []
    errors: list[str] = []
    for reference in expand_pack_references(references, catalog.manifest):
        try:
            packs.append(
                build_pack(reference=reference, catalog=catalog, commit=commit)
            )
        except ConfigError as error:
            errors.append(str(error))
    return BuiltPacks(packs=packs, errors=errors)


def build_selected_packs(
    *,
    references: list[PackReference],
    catalog: SourceCatalog,
    commit: str | None = None,
) -> list[Pack]:
    """The referenced packs; raises the first error when any cannot build."""
    built = build_packs(references=references, catalog=catalog, commit=commit)
    if built.errors:
        raise ConfigError(built.errors[0])
    return built.packs


def load_previous_packs(
    *, references: list[PackReference], root: Path
) -> dict[PackReference, Pack]:
    """The selected packs in the old pin's checkout at `root`, skipping any it lacks."""
    if not (root / MANIFEST_FILE_NAME).exists():
        return {}
    catalog = load_source_catalog(root)
    available = [
        reference
        for reference in references
        if reference.name == ALL_PACKS or reference.name in catalog.manifest.packs
    ]
    return {
        pack.reference: pack
        for pack in build_selected_packs(references=available, catalog=catalog)
    }


def load_packs(config: ResolvedConfig, lock: Lock | None = None) -> list[Pack]:
    """The selected packs at the pins in `lock`, or in the lock file by default.

    Fetches a locked commit the cache does not hold, and refuses a pack the source
    cannot build.
    """
    by_source = group_selected_packs(config)
    if not by_source:
        return []
    pins = read_lock(config.lock_file) if lock is None else lock
    packs: list[Pack] = []
    for source, references in by_source.items():
        resolved = resolve_source(
            name=source, source=config.values.sources[source], lock=pins
        )
        catalog = load_source_catalog(resolved.root)
        packs.extend(
            build_selected_packs(
                references=references, catalog=catalog, commit=resolved.commit
            )
        )
    return packs
