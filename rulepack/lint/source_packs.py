from pathlib import Path

from pydantic import Field

from rulepack.config import ConfigError, StrictModel
from rulepack.packs.manifest import load_manifest
from rulepack.packs.sources import build_pack, discover_source_checks


class SourcePacksReport(StrictModel):
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def check_source_packs(root: Path) -> SourcePacksReport:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    manifest = load_manifest(root)
    discovered = discover_source_checks(root)
    errors: list[str] = []
    for name in manifest.packs:
        try:
            build_pack(root.name, name, manifest, discovered)
        except ConfigError as error:
            errors.append(str(error))
    listed = {check for pack in manifest.packs.values() for check in pack.checks}
    unlisted = discovered.checks.keys() - listed - set(manifest.private)
    warnings = [
        f"check {check!r} is in no pack; list it in a pack or in `private`"
        for check in sorted(unlisted)
    ]
    return SourcePacksReport(errors=errors, warnings=warnings)
