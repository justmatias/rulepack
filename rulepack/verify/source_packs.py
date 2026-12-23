from collections.abc import Iterable
from pathlib import Path

from rulepack.config import PackReference
from rulepack.lint import StepResult
from rulepack.packs import ALL_PACKS, load_source_catalog
from rulepack.sgconfig import RuleDocument

from .rule_tests import run_checks_rule_tests

EXAMPLE_SIDES = ("valid", "invalid")


def check_source_packs(root: Path) -> StepResult:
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
            cases=catalog.read_rule_test_documents(), exported=exported
        )
    )
    if not errors:
        errors.extend(
            run_checks_rule_tests(
                checks_root=catalog.discovered.checks_root, root=root
            ).messages
        )
    return StepResult(ok=not errors, messages=errors)


def find_missing_examples(
    *, cases: Iterable[RuleDocument], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    for case in cases:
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
