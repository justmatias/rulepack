from pathlib import Path

from rulepack.config import PackReference
from rulepack.packs import ALL_PACKS, load_source_catalog, resolve_inside
from rulepack.sgconfig import list_rule_yaml, read_rule_documents

from .rule_tests import run_checks_rule_tests

EXAMPLE_SIDES = ("valid", "invalid")


def check_source_packs(root: Path) -> list[str]:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    catalog = load_source_catalog(root)
    errors = catalog.build_packs(
        references=[PackReference(source=root.name, name=ALL_PACKS)]
    ).errors
    listed = {
        check for pack in catalog.manifest.packs.values() for check in pack.checks
    }
    unlisted = catalog.discovered.checks.keys() - listed - set(catalog.manifest.private)
    errors.extend(
        f"check {check!r} is in no pack; list it in a pack or in `private`"
        for check in sorted(unlisted)
    )
    exported = listed & catalog.discovered.checks.keys()
    errors.extend(
        find_missing_examples(
            root=root,
            test_directories=catalog.discovered.test_directories,
            exported=exported,
        )
    )
    if not errors:
        errors.extend(
            run_checks_rule_tests(
                checks_root=catalog.discovered.checks_root, root=root
            ).messages
        )
    return errors


def find_missing_examples(
    *, root: Path, test_directories: tuple[Path, ...], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    # A file under several test folders is read once.
    paths = dict.fromkeys(
        resolve_inside(root=root, relative=path, field_label="rule test")
        for directory in sorted(test_directories)
        for path in list_rule_yaml(directory)
    )
    for path in paths:
        for case in read_rule_documents(path):
            if case.id in covered:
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
