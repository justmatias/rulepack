import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError

from rulepack.core.errors import ConfigError
from rulepack.core.shared import describe_validation_error


def read_toml_model[Model: BaseModel](path: Path, model: type[Model]) -> Model:
    try:
        return model.model_validate(tomllib.loads(path.read_text(encoding="utf-8-sig")))
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path}: expected UTF-8 encoded TOML") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: invalid TOML ({error})") from error
    except ValidationError as error:
        raise ConfigError(f"{path}: {describe_validation_error(error)}") from error
