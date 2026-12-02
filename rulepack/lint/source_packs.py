from pathlib import Path

from rulepack.config import ConfigError
from rulepack.packs.manifest import load_manifest
from rulepack.packs.sources import build_pack, discover_source_checks


def check_source_packs(root: Path) -> list[str]:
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
    errors.extend(
        f"check {check!r} is in no pack; list it in a pack or in `private`"
        for check in sorted(unlisted)
    )
    return errors
