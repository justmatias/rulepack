from pathlib import Path

from pydantic import Field

from rulepack.config import ConfigError, StrictModel
from rulepack.lint.merged_sgconfig import list_rule_yaml, read_rule_documents
from rulepack.packs.manifest import Manifest, load_manifest
from rulepack.packs.sources import build_pack


class SourcePacksReport(StrictModel):
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def read_check_ids(path: Path) -> set[str]:
    return {
        document["id"]
        for document in read_rule_documents(path)
        if isinstance(document, dict) and isinstance(document.get("id"), str)
    }


def find_misnamed_checks(manifest: Manifest) -> list[str]:
    """Listed checks whose file exists but defines no rule with the file's name."""
    errors: list[str] = []
    listed = sorted({
        check for pack in manifest.packs.values() for check in pack.checks
    })
    for check in listed:
        path = manifest.checks_dir / f"{check}.yml"
        if not path.is_file():
            continue
        expected = Path(check).name
        ids = read_check_ids(path)
        if expected not in ids:
            found = ", ".join(sorted(ids)) or "no id"
            errors.append(f"{path}: has {found}, but the file is named {expected!r}")
    return errors


def find_unlisted_checks(manifest: Manifest) -> list[str]:
    """Checks in checks_dir that no pack lists and `private` does not name."""
    listed = {check for pack in manifest.packs.values() for check in pack.checks}
    present = {
        path.relative_to(manifest.checks_dir).with_suffix("").as_posix()
        for path in list_rule_yaml(manifest.checks_dir)
    }
    return sorted(present - listed - set(manifest.private))


def check_source_packs(root: Path) -> SourcePacksReport:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    manifest = load_manifest(root)
    errors: list[str] = []
    for name in manifest.packs:
        try:
            build_pack(root.name, name, manifest)
        except ConfigError as error:
            errors.append(str(error))
    errors.extend(find_misnamed_checks(manifest))
    warnings = [
        f"check {check!r} is in no pack; list it in a pack or in `private`"
        for check in find_unlisted_checks(manifest)
    ]
    return SourcePacksReport(errors=errors, warnings=warnings)
