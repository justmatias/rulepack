import tomllib
from pathlib import Path

from pydantic import ValidationError

from rulepack.errors import ConfigError

from .project_paths import CHECKS_DIR_NAME, find_config_path, find_git_root
from .settings import Origin, PathSource, ProjectConfig, ResolvedConfig, StrictModel

LOCK_FILE_NAME = "rulepack.lock"


def read_toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path}: expected UTF-8 encoded TOML") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: invalid TOML ({error})") from error


def collect_origins(model: StrictModel, prefix: str = "") -> dict[str, Origin]:
    origins: dict[str, Origin] = {}
    for name, value in model:
        key = f"{prefix}{name}"
        if isinstance(value, StrictModel):
            origins.update(collect_origins(value, f"{key}."))
        else:
            origins[key] = "file" if name in model.model_fields_set else "default"
    return origins


def resolve_path(path: Path, base: Path) -> Path:
    return base / path.expanduser()


def validate(data: dict[str, object], origin: str) -> ProjectConfig:
    if "checks_dir" in data:
        raise ConfigError(
            f"{origin}: checks_dir was removed; rulepack reads local checks from "
            f"{CHECKS_DIR_NAME}/. Move them there and delete the setting."
        )
    try:
        return ProjectConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(f"{origin}: {error}") from error


def resolve_config(*, start: Path | None = None) -> ResolvedConfig:
    """Resolve the project config. Its paths are relative to the config root."""
    start = (start or Path.cwd()).resolve()
    git_root = find_git_root(start)
    config_file = find_config_path(start, git_root)
    root = config_file.parent if config_file else (git_root or start)

    project_config = validate(
        read_toml(config_file) if config_file else {}, str(config_file)
    )
    origins = collect_origins(project_config)
    for name, source in project_config.sources.items():
        if isinstance(source, PathSource):
            project_config.sources[name] = source.model_copy(
                update={"path": resolve_path(source.path, root)}
            )

    return ResolvedConfig(
        root=root,
        git_root=git_root,
        file=config_file,
        lock_file=root / LOCK_FILE_NAME,
        values=project_config,
        origins=origins,
    )
