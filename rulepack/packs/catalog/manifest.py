import os
from pathlib import Path

from pydantic import Field

from rulepack.config import ConfigError, PackName, read_toml_model
from rulepack.utils import StrictModel

MANIFEST_FILE_NAME = "packs.toml"


class ManifestPack(StrictModel):
    checks: list[str] = Field(description="IDs of the checks the pack ships.")


class Manifest(StrictModel):
    packs: dict[PackName, ManifestPack] = Field(
        default_factory=dict, description="The packs the source offers, by name."
    )
    private: list[str] = Field(
        default_factory=list, description="IDs of checks that no pack ships on purpose."
    )


def resolve_inside(*, root: Path, relative: Path, field_label: str) -> Path:
    """`root / relative`, which must not leave `root`."""
    # Path.resolve raises RuntimeError for a symlink loop on Python 3.12.
    path = Path(os.path.realpath(root / relative))
    if not path.is_relative_to(os.path.realpath(root)):
        raise ConfigError(f"{root}: {field_label} escapes the source")
    return path


def read_manifest(root: Path) -> Manifest:
    """Read and validate a source's packs.toml."""
    path = resolve_inside(
        root=root, relative=Path(MANIFEST_FILE_NAME), field_label=MANIFEST_FILE_NAME
    )
    if not path.is_file():
        raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
    return read_toml_model(path, Manifest)
