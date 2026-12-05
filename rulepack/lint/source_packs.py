from pathlib import Path

from rulepack.config import ConfigError
from rulepack.packs.manifest import load_manifest, resolve_inside
from rulepack.packs.sources import build_pack, discover_source_checks
from rulepack.sgconfig import list_rule_yaml

from .merged_sgconfig import read_pack_test_cases

EXAMPLE_SIDES = ("valid", "invalid")


def check_source_packs(root: Path, *, require_examples: bool) -> list[str]:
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
    if require_examples:
        exported = listed & discovered.checks.keys()
        errors.extend(
            find_missing_examples(root, discovered.test_directories, exported)
        )
    return errors


def find_missing_examples(
    root: Path, test_directories: tuple[Path, ...], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    test_files = dict.fromkeys(
        resolve_inside(root, path, "rule test")
        for directory in test_directories
        for path in list_rule_yaml(directory)
    )
    for test_file in test_files:
        for case in read_pack_test_cases(test_file, exported):
            covered[case["id"]].update(
                side
                for side in EXAMPLE_SIDES
                if isinstance(case.get(side), list) and case[side]
            )
    return [
        f"check {check!r} has no {side} example in the rule tests"
        for check in sorted(exported)
        for side in EXAMPLE_SIDES
        if side not in covered[check]
    ]
