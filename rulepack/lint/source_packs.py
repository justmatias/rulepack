from pathlib import Path

from rulepack.config import ConfigError, PackReference
from rulepack.packs import (
    build_pack,
    load_source_catalog,
    resolve_inside,
)
from rulepack.sgconfig import list_rule_yaml

from .merged_sgconfig import read_pack_test_cases

EXAMPLE_SIDES = ("valid", "invalid")


def check_source_packs(root: Path, *, require_examples: bool) -> list[str]:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    catalog = load_source_catalog(root)
    errors: list[str] = []
    for name in catalog.manifest.packs:
        try:
            build_pack(
                reference=PackReference(source=root.name, name=name), catalog=catalog
            )
        except ConfigError as error:
            errors.append(str(error))
    listed = {
        check for pack in catalog.manifest.packs.values() for check in pack.checks
    }
    unlisted = catalog.discovered.checks.keys() - listed - set(catalog.manifest.private)
    errors.extend(
        f"check {check!r} is in no pack; list it in a pack or in `private`"
        for check in sorted(unlisted)
    )
    if require_examples:
        exported = listed & catalog.discovered.checks.keys()
        errors.extend(
            find_missing_examples(
                root=root,
                test_directories=catalog.discovered.test_directories,
                exported=exported,
            )
        )
    return errors


def find_missing_examples(
    *, root: Path, test_directories: tuple[Path, ...], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    test_files = dict.fromkeys(
        resolve_inside(root=root, relative=path, field_label="rule test")
        for directory in test_directories
        for path in list_rule_yaml(directory)
    )
    for test_file in test_files:
        for case in read_pack_test_cases(test_file, exported):
            covered[case.id].update(
                side
                for side in EXAMPLE_SIDES
                if isinstance(case.body.get(side), list) and case.body[side]
            )
    return [
        f"check {check!r} has no {side} example in the rule tests"
        for check in sorted(exported)
        for side in EXAMPLE_SIDES
        if side not in covered[check]
    ]
