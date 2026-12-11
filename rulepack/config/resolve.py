import tomllib
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from rulepack.errors import ConfigError

from .project_paths import find_config_path, find_git_root
from .settings import PathSource, ProjectConfig, ResolvedConfig, Source, StrictModel

LOCK_FILE_NAME = "rulepack.lock"


def read_toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: invalid TOML ({error})") from error


def collect_sources(model: StrictModel, prefix: str = "") -> dict[str, Source]:
    sources: dict[str, Source] = {}
    for name, value in model:
        key = f"{prefix}{name}"
        if isinstance(value, StrictModel):
            sources.update(collect_sources(value, f"{key}."))
        else:
            sources[key] = "file" if name in model.model_fields_set else "default"
    return sources


def get_config_table(data: dict[str, Any], parents: list[str]) -> dict[str, Any]:
    for parent in parents:
        data = data[parent]
    return data


def resolve_path(path: Path, base: Path) -> Path:
    return base / path.expanduser()


def validate(data: dict[str, object], origin: str) -> ProjectConfig:
    try:
        return ProjectConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(f"{origin}: {error}") from error


def resolve_config(
    *, checks_dir: Path | None = None, start: Path | None = None
) -> ResolvedConfig:
    """Resolve the project config and the optional checks_dir flag.

    The flag path is relative to the current directory. File and default paths
    are relative to the config root.
    """
    current_directory = Path.cwd()
    start = (start or current_directory).resolve()
    git_root = find_git_root(start)
    config_file = find_config_path(start, git_root)
    root = config_file.parent if config_file else (git_root or start)

    project_config = validate(
        read_toml(config_file) if config_file else {}, str(config_file)
    )
    sources = collect_sources(project_config)
    project_config.checks_dir = resolve_path(project_config.checks_dir, root)
    project_config.fixtures.invalid = [
        resolve_path(path, root) for path in project_config.fixtures.invalid
    ]
    for name, source in project_config.sources.items():
        if isinstance(source, PathSource):
            project_config.sources[name] = source.model_copy(
                update={"path": resolve_path(source.path, root)}
            )
    if checks_dir is not None:
        project_config.checks_dir = resolve_path(checks_dir, current_directory)
        sources["checks_dir"] = "flag"

    return ResolvedConfig(
        root=root,
        git_root=git_root,
        file=config_file,
        lock_file=root / LOCK_FILE_NAME,
        values=project_config,
        sources=sources,
    )
