from collections.abc import Iterable
from pathlib import Path
from typing import assert_never

from rulepack.core.models.config import PackReference, ResolvedConfig
from rulepack.core.models.lint import StepFailedError, StepPassed, StepSkipped
from rulepack.core.models.packs import ALL_PACKS, SourceCatalog
from rulepack.core.models.rules import RuleTestDocument
from rulepack.core.ports import RuleEngine, SourceCatalogStore

__all__ = ["check_source_packs", "run_local_rule_tests"]

EXAMPLE_SIDES = ("valid", "invalid")


def run_local_rule_tests(
    *, config: ResolvedConfig, engine: RuleEngine
) -> StepPassed | StepSkipped | StepFailedError:
    """Run only the project's local rule tests, never falling back to dependencies."""
    return engine.run_local_rule_tests(root=config.root, checks_dir=config.checks_dir)


def find_missing_examples(
    *, cases: Iterable[RuleTestDocument], exported: set[str]
) -> list[str]:
    """Each exported check and side that no document in the rule tests covers."""
    covered: dict[str, set[str]] = {check: set() for check in exported}
    for case in cases:
        if case.id in covered:
            covered[case.id].update(
                side for side in EXAMPLE_SIDES if getattr(case, side)
            )
    return [
        f"check {check!r} has no {side} example in the rule tests"
        for check in sorted(exported)
        for side in EXAMPLE_SIDES
        if side not in covered[check]
    ]


def check_source_packs(
    *, root: Path, catalogs: SourceCatalogStore, engine: RuleEngine
) -> StepPassed | StepFailedError:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    manifest = catalogs.read_manifest(root)
    source = engine.discover_source_checks(root=root)
    catalog = SourceCatalog(root=root, manifest=manifest, discovered=source.checks)
    built = catalog.build_packs(
        # A filesystem root has no folder name to use as the source name.
        references=[PackReference(source=root.name or ".", name=ALL_PACKS)]
    )
    listed = {
        check for pack in catalog.manifest.packs.values() for check in pack.checks
    }
    unlisted = catalog.discovered.checks.keys() - listed - set(catalog.manifest.private)
    exported = listed & catalog.discovered.checks.keys()
    errors = [
        *built.errors,
        *(
            f"check {check!r} is in no pack; list it in a pack or in `private`"
            for check in sorted(unlisted)
        ),
        *find_missing_examples(
            cases=source.read_rule_test_documents(), exported=exported
        ),
    ]
    if errors:
        return StepFailedError(messages=errors)
    tested = source.run_rule_tests(root=root)
    match tested:
        case StepFailedError():
            return tested
        case StepPassed() | StepSkipped():
            return StepPassed()
        case _ as unreachable:
            assert_never(unreachable)
