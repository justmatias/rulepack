import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError

from rulepack.errors import ConfigError
from rulepack.utils import describe_validation_error

from .project_paths import ProjectLocation
from .settings import PathSource, ProjectConfig, ResolvedConfig

LOCK_FILE_NAME = "rulepack.lock"


def read_toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path}: expected UTF-8 encoded TOML") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: invalid TOML ({error})") from error


def resolve_path(path: Path, base: Path) -> Path:
    return base / path.expanduser()


def read_toml_model[Model: BaseModel](path: Path, model: type[Model]) -> Model:
    try:
        return model.model_validate(read_toml(path))
    except ValidationError as error:
        raise ConfigError(f"{path}: {describe_validation_error(error)}") from error


def resolve_config(*, start: Path | None = None) -> ResolvedConfig:
    """Resolve the project config. Its paths are relative to the config root."""
    project = ProjectLocation.locate((start or Path.cwd()).resolve())
    root, config_file = project.root, project.config_file

    project_config = (
        read_toml_model(config_file, ProjectConfig) if config_file else ProjectConfig()
    )
    sources = {
        name: source.model_copy(update={"path": resolve_path(source.path, root)})
        if isinstance(source, PathSource)
        else source
        for name, source in project_config.sources.items()
    }

    return ResolvedConfig(
        root=root,
        git_root=project.git_root,
        file=config_file,
        lock_file=root / LOCK_FILE_NAME,
        values=project_config.model_copy(update={"sources": sources}),
    )
