from pathlib import Path

from rulepack.adapters.runtime import resolve_inside
from rulepack.config import ConfigError, read_toml_model
from rulepack.core.models.packs import Manifest

MANIFEST_FILE_NAME = "packs.toml"


def read_manifest(root: Path) -> Manifest:
    """Read and validate a source's packs.toml."""
    path = resolve_inside(
        root=root, relative=Path(MANIFEST_FILE_NAME), field_label=MANIFEST_FILE_NAME
    )
    if not path.is_file():
        raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
    return read_toml_model(path, Manifest)
