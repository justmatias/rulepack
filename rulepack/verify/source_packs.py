from collections.abc import Iterator
from pathlib import Path

from rulepack.config import CHECKS_DIR_NAME, PackReference
from rulepack.packs import ALL_PACKS, load_source_catalog, resolve_inside
from rulepack.sgconfig import (
    RuleDocument,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)

from .rule_tests import execute_checks_rule_tests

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
        checks_dir = resolve_inside(
            root=root, relative=Path(CHECKS_DIR_NAME), field_label=CHECKS_DIR_NAME
        )
        checks_root = load_checks_root(
            checks_dir=checks_dir,
            resolve_sgconfig=lambda path: resolve_inside(
                root=root, relative=path, field_label="sgconfig"
            ),
        )
        errors.extend(execute_checks_rule_tests(checks_root=checks_root, root=root))
    return errors


def find_missing_examples(
    *, root: Path, test_directories: tuple[Path, ...], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    check_ids_by_directory = dict.fromkeys(test_directories, exported)
    for cases in iter_pack_test_documents_by_file(
        check_ids_by_directory, source_root=root
    ):
        for case in cases:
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


def iter_pack_test_documents_by_file(
    check_ids_by_directory: dict[Path, set[str]], *, source_root: Path
) -> Iterator[list[RuleDocument]]:
    """The rule test documents of the given checks, one list per file.

    A file under several of the directories is read once, for all their checks.
    """
    check_ids_by_file: dict[Path, set[str]] = {}
    for directory, check_ids in sorted(check_ids_by_directory.items()):
        for path in list_rule_yaml(directory):
            resolved = resolve_inside(
                root=source_root, relative=path, field_label="rule test"
            )
            check_ids_by_file.setdefault(resolved, set()).update(check_ids)
    for path, check_ids in check_ids_by_file.items():
        yield [case for case in read_rule_documents(path) if case.id in check_ids]
