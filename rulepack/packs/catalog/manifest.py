from pathlib import Path

from pydantic import Field, ValidationError

from rulepack.config import ConfigError, PackName, StrictModel, read_toml
from rulepack.utils import resolve_path_inside

MANIFEST_FILE_NAME = "packs.toml"


class ManifestPack(StrictModel):
    checks: list[str]


class Manifest(StrictModel):
    packs: dict[PackName, ManifestPack] = Field(default_factory=dict)
    private: list[str] = Field(default_factory=list)


def resolve_inside(*, root: Path, relative: Path, field_label: str) -> Path:
    """`root / relative`, which must not leave `root`."""
    try:
        return resolve_path_inside(root=root, relative=relative)
    except ValueError as error:
        raise ConfigError(f"{root}: {field_label} escapes the source") from error


def load_manifest(root: Path) -> Manifest:
    """Read and validate a source's packs.toml."""
    path = root / MANIFEST_FILE_NAME
    if not path.is_file():
        raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
    try:
        return Manifest.model_validate(read_toml(path))
    except ValidationError as error:
        raise ConfigError(f"{path}: {error}") from error
