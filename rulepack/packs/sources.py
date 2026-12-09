from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from rulepack.config import (
    CONFIG_FILE_NAME,
    ConfigError,
    GitSource,
    PackSource,
    ProjectConfig,
    ResolvedConfig,
    StrictModel,
    read_toml,
)
from rulepack.sgconfig import (
    build_conventional_sgconfig,
    find_sgconfig,
    list_rule_yaml,
    read_rule_documents,
    read_sgconfig,
)

from .fetch import fetch_commit, resolve_ref
from .lock import Lock, LockEntry, read_lock
from .manifest import Manifest, load_manifest, resolve_inside

LOCK_COMMAND = "run `rulepack packs lock`"


class Pack(StrictModel):
    source: str
    name: str
    checks: dict[str, dict[str, Any]]
    test_directories: tuple[Path, ...]
    commit: str | None = None


class SourceChecks(StrictModel):
    checks: dict[str, dict[str, Any]]
    test_directories: tuple[Path, ...]


class SourceTestConfig(BaseModel):
    test_dir: Path = Field(alias="testDir")


class SourceSgconfig(BaseModel):
    rule_directories: list[Path] = Field(default_factory=list, alias="ruleDirs")
    test_configs: list[SourceTestConfig] | None = Field(None, alias="testConfigs")


class SourceLayout(StrictModel):
    # The folder the sgconfig's relative paths start from.
    base: Path
    sgconfig: SourceSgconfig


def read_source_layout(root: Path) -> SourceLayout:
    """The source's ast-grep config, found the way `rulepack lint` finds it there."""
    config_file = resolve_inside(root, Path(CONFIG_FILE_NAME), CONFIG_FILE_NAME)
    settings = read_toml(config_file) if config_file.is_file() else {}
    try:
        configured = TypeAdapter(Path | None).validate_python(
            settings.get("checks_dir")
        )
    except ValidationError as error:
        raise ConfigError(f"{config_file}: invalid checks_dir path") from error
    checks_dir = resolve_inside(
        root, configured or ProjectConfig().checks_dir, "checks_dir"
    )
    found = find_sgconfig(checks_dir)
    if found is None:
        conventional = build_conventional_sgconfig(
            checks_dir, required="checks_dir" in settings
        )
        return SourceLayout(
            base=checks_dir, sgconfig=SourceSgconfig.model_validate(conventional)
        )
    # Resolved before reading: a symlink must not lead out of the source.
    path = resolve_inside(root, found, "sgconfig")
    try:
        sgconfig = SourceSgconfig.model_validate(read_sgconfig(path))
    except ValidationError as error:
        raise ConfigError(f"{path}: {error}") from error
    return SourceLayout(base=path.parent, sgconfig=sgconfig)


def discover_source_checks(root: Path) -> SourceChecks:
    layout = read_source_layout(root)
    sgconfig = layout.sgconfig
    test_directories = tuple(
        dict.fromkeys(
            resolve_inside(root, layout.base / entry.test_dir, "testDir")
            for entry in sgconfig.test_configs or []
        )
    )
    files = dict.fromkeys(
        resolve_inside(root, path, "rule file")
        for directory in sgconfig.rule_directories
        for path in list_rule_yaml(
            resolve_inside(root, layout.base / directory, "ruleDir")
        )
    )
    checks: dict[str, dict[str, Any]] = {}
    for path in files:
        for document in read_rule_documents(path):
            if document is None:
                continue
            check_id = document.get("id") if isinstance(document, dict) else None
            if not isinstance(check_id, str) or not check_id:
                raise ConfigError(f"{path} has a rule with no id")
            if check_id in checks:
                raise ConfigError(f"{path}: duplicate check id {check_id!r}")
            checks[check_id] = document
    return SourceChecks(checks=checks, test_directories=test_directories)


class SourceCatalog(StrictModel):
    manifest: Manifest
    discovered: SourceChecks


def load_source_catalog(root: Path) -> SourceCatalog:
    """The packs.toml and discovered checks of the source checked out at `root`."""
    return SourceCatalog(
        manifest=load_manifest(root), discovered=discover_source_checks(root)
    )


def find_locked_entry(name: str, source: GitSource, lock: Lock) -> LockEntry:
    entry = lock.sources.get(name)
    if entry is None:
        raise ConfigError(f"source {name!r} is not in the lock; {LOCK_COMMAND}")
    if not entry.matches(source):
        raise ConfigError(
            f"source {name!r} changed since it was locked "
            f"({entry.git}@{entry.ref}); {LOCK_COMMAND}"
        )
    return entry


class ResolvedSource(StrictModel):
    root: Path
    commit: str | None = None


def resolve_source(name: str, source: PackSource, lock: Lock) -> ResolvedSource:
    if not isinstance(source, GitSource):
        return ResolvedSource(root=source.path)
    entry = find_locked_entry(name, source, lock)
    return ResolvedSource(
        root=fetch_commit(entry.git, entry.commit), commit=entry.commit
    )


def lock_sources(
    *,
    config: ResolvedConfig,
    update: set[str],
    previous: Lock | None = None,
    selected_only: bool = False,
) -> Lock:
    """Pin every git source: keep unchanged pins, re-resolve the ones in `update`."""
    if previous is None:
        previous = read_lock(config.lock_file)
    lock = Lock(sources=previous.sources.copy()) if selected_only else Lock()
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
                commit=resolve_ref(source.git, source.ref),
            )
        fetch_commit(entry.git, entry.commit)
        lock.sources[name] = entry
    return lock


def build_pack(
    source: str,
    name: str,
    manifest: Manifest,
    discovered: SourceChecks,
    *,
    commit: str | None = None,
) -> Pack:
    if name not in manifest.packs:
        raise ConfigError(f"source {source!r} has no pack {name!r}")
    checks: dict[str, dict[str, Any]] = {}
    for check_id in manifest.packs[name].checks:
        if check_id in checks:
            raise ConfigError(f"pack '{source}/{name}' lists check {check_id!r} twice")
        if check_id not in discovered.checks:
            raise ConfigError(f"pack '{source}/{name}' is missing check {check_id!r}")
        checks[check_id] = discovered.checks[check_id]
    return Pack(
        source=source,
        name=name,
        checks=checks,
        test_directories=discovered.test_directories,
        commit=commit,
    )


def parse_pack_selection(selected: str) -> tuple[str, str]:
    source, separator, name = selected.partition("/")
    if not separator or not name or "/" in name:
        raise ConfigError(f"pack {selected!r}: select packs as '<source>/<pack>'")
    return source, name


def group_selected_packs(config: ResolvedConfig) -> dict[str, list[str]]:
    """The selected `<source>/<pack>` names grouped by source, in config order."""
    by_source: dict[str, list[str]] = {}
    for selected in dict.fromkeys(config.values.packs):
        source, name = parse_pack_selection(selected)
        if source not in config.values.sources:
            raise ConfigError(f"pack {selected!r}: no source named {source!r}")
        by_source.setdefault(source, []).append(name)
    return by_source


def load_packs(config: ResolvedConfig) -> list[Pack]:
    """The selected packs, fetching a locked commit the cache does not hold."""
    by_source = group_selected_packs(config)
    if not by_source:
        return []
    lock = read_lock(config.lock_file)
    packs: list[Pack] = []
    for source, names in by_source.items():
        resolved = resolve_source(source, config.values.sources[source], lock)
        catalog = load_source_catalog(resolved.root)
        packs.extend(
            build_pack(
                source,
                name,
                catalog.manifest,
                catalog.discovered,
                commit=resolved.commit,
            )
            for name in names
        )
    return packs
