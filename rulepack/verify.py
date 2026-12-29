from collections.abc import Iterable
from pathlib import Path
from typing import assert_never

from rulepack.core.errors import LintError
from rulepack.core.models.config import PackReference, ResolvedConfig
from rulepack.core.models.lint import (
    EngineError,
    StepFailedError,
    StepPassed,
    StepSkipped,
)
from rulepack.core.models.packs import ALL_PACKS
from rulepack.core.models.rules import RuleTestDocument
from rulepack.engine import run_rule_tests
from rulepack.packs import (
    load_source_catalog,
    load_source_checks_root,
    read_source_rule_tests,
)
from rulepack.sgconfig import ChecksRoot, list_rule_yaml

__all__ = ["check_source_packs", "run_local_rule_tests"]

EXAMPLE_SIDES = ("valid", "invalid")


def run_checks_rule_tests(
    *, checks_root: ChecksRoot | None, root: Path
) -> StepPassed | StepSkipped | StepFailedError:
    """Run ast-grep rule tests for `checks_root`."""
    # A missing configured `testDir` still runs so ast-grep reports the error.
    if checks_root is None or not any(
        not directory.is_dir() or list_rule_yaml(directory)
        for directory in checks_root.sgconfig.list_test_directories()
    ):
        return StepSkipped(reason="no local rule tests found")
    with checks_root.open_config() as sgconfig_path:
        outcome = run_rule_tests(sgconfig=sgconfig_path, root=root)
    if isinstance(outcome, EngineError):
        raise LintError("\n".join(outcome.messages))
    return StepFailedError(messages=outcome) if outcome else StepPassed()


def run_local_rule_tests(
    config: ResolvedConfig,
) -> StepPassed | StepSkipped | StepFailedError:
    """Run only the project's local rule tests, never falling back to dependencies."""
    return run_checks_rule_tests(
        checks_root=ChecksRoot.load(checks_dir=config.checks_dir),
        root=config.root,
    )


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


def check_source_packs(root: Path) -> StepPassed | StepFailedError:
    """Load the repo's own packs.toml the way a consumer would, and report problems."""
    catalog = load_source_catalog(root)
    built = catalog.build_packs(
        references=[PackReference(source=root.name, name=ALL_PACKS)]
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
            cases=read_source_rule_tests(catalog), exported=exported
        ),
    ]
    if errors:
        return StepFailedError(messages=errors)
    tested = run_checks_rule_tests(checks_root=load_source_checks_root(root), root=root)
    match tested:
        case StepFailedError():
            return tested
        case StepPassed() | StepSkipped():
            return StepPassed()
        case _ as unreachable:
            assert_never(unreachable)
