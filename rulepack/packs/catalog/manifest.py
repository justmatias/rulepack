from pathlib import Path

from pydantic import Field, field_validator

from rulepack.adapters.runtime import resolve_inside
from rulepack.config import ConfigError, PackName, read_toml_model
from rulepack.core.shared import StrictModel

MANIFEST_FILE_NAME = "packs.toml"
ALL_PACKS = "*"


class ManifestPack(StrictModel):
    checks: list[str] = Field(description="IDs of the checks the pack ships.")


class Manifest(StrictModel):
    packs: dict[PackName, ManifestPack] = Field(
        default_factory=dict, description="The packs the source offers, by name."
    )
    private: list[str] = Field(
        default_factory=list, description="IDs of checks that no pack ships on purpose."
    )

    @field_validator("packs")
    @classmethod
    def reject_all_packs_name(
        cls, packs: dict[PackName, ManifestPack]
    ) -> dict[PackName, ManifestPack]:
        if ALL_PACKS in packs:
            raise ValueError(
                f"a pack cannot be named {ALL_PACKS!r}, "
                "which selects every pack of a source"
            )
        return packs


def read_manifest(root: Path) -> Manifest:
    """Read and validate a source's packs.toml."""
    path = resolve_inside(
        root=root, relative=Path(MANIFEST_FILE_NAME), field_label=MANIFEST_FILE_NAME
    )
    if not path.is_file():
        raise ConfigError(f"{root} has no {MANIFEST_FILE_NAME}")
    return read_toml_model(path, Manifest)
