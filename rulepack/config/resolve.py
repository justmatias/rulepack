import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import (
    LOCK_FILE_NAME,
    PackSource,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.shared import describe_validation_error

from .project_paths import locate_project


def read_toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path}: expected UTF-8 encoded TOML") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: invalid TOML ({error})") from error


def read_toml_model[Model: BaseModel](path: Path, model: type[Model]) -> Model:
    try:
        return model.model_validate(read_toml(path))
    except ValidationError as error:
        raise ConfigError(f"{path}: {describe_validation_error(error)}") from error


def expand_home(source: PackSource) -> PackSource:
    """A path source with a leading `~` expanded; other sources as they are."""
    if not isinstance(source, PathSource):
        return source
    return source.model_copy(update={"path": source.path.expanduser()})


def resolve_config(*, start: Path | None = None) -> ResolvedConfig:
    """Resolve the project config. Its paths are relative to the config root."""
    project = locate_project((start or Path.cwd()).resolve())
    root, config_file = project.root, project.config_file

    project_config = (
        read_toml_model(config_file, ProjectConfig) if config_file else ProjectConfig()
    )
    sources = {
        name: expand_home(source).resolve_paths(root)
        for name, source in project_config.sources.items()
    }

    return ResolvedConfig(
        root=root,
        git_root=project.git_root,
        file=config_file,
        lock_file=root / LOCK_FILE_NAME,
        values=project_config.model_copy(update={"sources": sources}),
    )
