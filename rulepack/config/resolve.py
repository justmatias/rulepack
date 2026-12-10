import tomllib
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from rulepack.errors import ConfigError

from .project_paths import find_config_path, find_git_root
from .settings import PathSource, ProjectConfig, ResolvedConfig, Source, StrictModel

# Keys whose values are paths (or lists of paths) relative to the config file.
PATH_KEYS = {"checks_dir", "fixtures.invalid"}
LOCK_FILE_NAME = "rulepack.lock"


def read_toml(path: Path) -> dict[str, Any]:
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


def absolute(value: Any, base: Path) -> Any:
    if isinstance(value, list):
        return [absolute(item, base) for item in value]
    path = Path(value).expanduser()
    return path if path.is_absolute() else base / path


def validate(data: dict[str, Any], origin: str) -> ProjectConfig:
    try:
        return ProjectConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(f"{origin}: {error}") from error


def resolve_config(
    overrides: dict[str, Any] | None = None, start: Path | None = None
) -> ResolvedConfig:
    """Merge built-in defaults, the repo config and flags, in that order.

    `overrides` maps dotted keys (`checks_dir`, `scan.exclude`) to flag values;
    None means the flag was not given. Flag paths resolve against the current
    directory, file and default paths against the config file's directory.
    """
    current_directory = Path.cwd()
    start = (start or current_directory).resolve()
    git_root = find_git_root(start)
    config_file = find_config_path(start, git_root)
    root = config_file.parent if config_file else (git_root or start)

    file_config = validate(
        read_toml(config_file) if config_file else {}, str(config_file)
    )
    for name, source in file_config.sources.items():
        if isinstance(source, PathSource):
            file_config.sources[name] = source.model_copy(
                update={"path": absolute(source.path, root)}
            )
    merged = file_config.model_dump()
    sources = collect_sources(file_config)
    for key in PATH_KEYS:
        *parents, name = key.split(".")
        table = get_config_table(merged, parents)
        table[name] = absolute(table[name], root)
    for key, value in (overrides or {}).items():
        if value is None:
            continue
        if key not in sources:
            raise ConfigError(f"unknown config key '{key}'")
        *parents, name = key.split(".")
        table = get_config_table(merged, parents)
        table[name] = absolute(value, current_directory) if key in PATH_KEYS else value
        sources[key] = "flag"

    return ResolvedConfig(
        root=root,
        git_root=git_root,
        file=config_file,
        lock_file=root / LOCK_FILE_NAME,
        values=validate(merged, "resolved config"),
        sources=sources,
    )
