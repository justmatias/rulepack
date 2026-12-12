import tomllib
from pathlib import Path

from pydantic import Field, ValidationError

from rulepack.config import ConfigError, StrictModel

MANIFEST_FILE_NAME = "packs.toml"


class ManifestPack(StrictModel):
    checks: list[str]


class Manifest(StrictModel):
    packs: dict[str, ManifestPack] = Field(default_factory=dict)
    private: list[str] = Field(default_factory=list)


def resolve_inside(*, root: Path, relative: Path, field_label: str) -> Path:
    """`root / relative`, which must not leave `root`."""
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ConfigError(f"{root}: {field_label} escapes the source")
    return path


def load_manifest(root: Path) -> Manifest:
    """Read and validate a source's packs.toml."""
    path = root / MANIFEST_FILE_NAME
    if not path.is_file():
        raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
    try:
        return Manifest.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, ValidationError) as error:
        raise ConfigError(f"{path}: {error}") from error
