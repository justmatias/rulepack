from collections.abc import Callable
from dataclasses import replace

import pytest

from rulepack.adapters.engine.fake import FakeLoadedSourceChecks, FakeRuleEngine
from rulepack.adapters.storage.fake import FakeSourceCatalogStore
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import StepFailedError, StepPassed, StepSkipped
from rulepack.core.models.packs import (
    Manifest,
    ManifestPack,
    SourceCatalog,
    SourceChecks,
)
from rulepack.core.models.rules import RuleTestDocument
from rulepack.core.verify import check_source_packs, run_local_rule_tests
from tests.helpers.pure import build_rule_document


@pytest.mark.parametrize(
    "outcome",
    [
        StepPassed(),
        StepSkipped(reason="no rule tests"),
        StepFailedError(messages=["sample-error failed"]),
    ],
    ids=["passed", "skipped", "failed"],
)
def test_run_local_rule_tests_returns_the_engine_result_when_invoked(
    *,
    make_config: Callable[..., ResolvedConfig],
    fake_engine: FakeRuleEngine,
    outcome: StepPassed | StepSkipped | StepFailedError,
) -> None:
    engine = replace(fake_engine, local_rule_test_result=outcome)

    result = run_local_rule_tests(config=make_config(), engine=engine)

    assert result == outcome


@pytest.mark.parametrize(
    ("manifest", "checks", "rule_tests", "rule_test_result"),
    [
        pytest.param(
            Manifest(packs={"python-core": ManifestPack(checks=["sample-error"])}),
            ("sample-error",),
            [RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])],
            StepPassed(),
            id="all-listed",
        ),
        pytest.param(
            Manifest(
                packs={"python-core": ManifestPack(checks=["sample-error"])},
                private=["sample-warning"],
            ),
            ("sample-error", "sample-warning"),
            [
                RuleTestDocument(id="sample-warning", valid=["good"]),
                RuleTestDocument(id="sample-error", valid=["good"]),
                RuleTestDocument(id="sample-error", invalid=["bad"]),
            ],
            StepPassed(),
            id="split-examples-and-private-without-tests",
        ),
        pytest.param(
            Manifest(packs={"empty": ManifestPack(checks=[])}),
            (),
            [],
            StepSkipped(reason="no rule tests"),
            id="empty-packs-and-no-tests",
        ),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_source_checks_pass_when_the_source_is_valid(
    *,
    empty_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    manifest: Manifest,
    checks: tuple[str, ...],
    rule_tests: list[RuleTestDocument],
    rule_test_result: StepPassed | StepSkipped,
) -> None:
    discovered = SourceChecks(
        checks={check_id: build_rule_document(check_id) for check_id in checks},
        test_directories=(),
    )
    catalog = empty_catalog.model_copy(
        update={"manifest": manifest, "discovered": discovered}
    )
    source = replace(
        fake_source,
        discovered=discovered,
        rule_tests=rule_tests,
        rule_test_result=rule_test_result,
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=FakeSourceCatalogStore(catalog),
        engine=replace(fake_engine, source=source),
    )

    assert result == StepPassed()


@pytest.mark.parametrize(
    ("rule_tests", "missing_side"),
    [
        pytest.param(
            [RuleTestDocument(id="sample-error", invalid=["bad"])],
            "valid",
            id="missing-valid",
        ),
        pytest.param(
            [RuleTestDocument(id="sample-error", valid=["good"])],
            "invalid",
            id="missing-invalid",
        ),
    ],
)
def test_source_checks_name_the_side_when_one_side_is_missing(
    *,
    listed_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    rule_tests: list[RuleTestDocument],
    missing_side: str,
) -> None:
    source = replace(
        fake_source,
        discovered=listed_catalog.discovered,
        rule_tests=rule_tests,
    )

    result = check_source_packs(
        root=listed_catalog.root,
        catalogs=FakeSourceCatalogStore(listed_catalog),
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(
        messages=[
            f"check 'sample-error' has no {missing_side} example in the rule tests"
        ]
    )


def test_source_checks_name_both_sides_when_a_check_has_no_tests(
    *,
    empty_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    discovered = SourceChecks(
        checks={
            "sample-error": build_rule_document("sample-error"),
            "sample-warning": build_rule_document("sample-warning"),
        },
        test_directories=(),
    )
    catalog = empty_catalog.model_copy(
        update={
            "manifest": Manifest(
                packs={
                    "python-core": ManifestPack(
                        checks=["sample-error", "sample-warning"]
                    )
                }
            ),
            "discovered": discovered,
        }
    )
    source = replace(
        fake_source,
        discovered=discovered,
        rule_tests=[
            RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])
        ],
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=FakeSourceCatalogStore(catalog),
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(
        messages=[
            "check 'sample-warning' has no valid example in the rule tests",
            "check 'sample-warning' has no invalid example in the rule tests",
        ]
    )


@pytest.mark.parametrize(
    ("manifest", "checks", "rule_test_result", "expected_fault"),
    [
        pytest.param(
            Manifest(
                packs={
                    "python-core": ManifestPack(checks=["sample-error"]),
                    "core": ManifestPack(checks=["typo-check"]),
                }
            ),
            ("sample-error",),
            StepPassed(),
            "pack 'workspace/core' is missing check 'typo-check'",
            id="missing-check",
        ),
        pytest.param(
            Manifest(packs={"python-core": ManifestPack(checks=["sample-error"])}),
            ("sample-error", "sample-warning"),
            StepPassed(),
            "check 'sample-warning' is in no pack; list it in a pack or in `private`",
            id="unlisted-check",
        ),
        pytest.param(
            Manifest(packs={"python-core": ManifestPack(checks=["sample-error"])}),
            ("sample-error",),
            StepFailedError(messages=["sample-error failed"]),
            "sample-error failed",
            id="failing-rule-tests",
        ),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_source_checks_name_the_fault_when_the_source_is_broken(
    *,
    empty_catalog: SourceCatalog,
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    manifest: Manifest,
    checks: tuple[str, ...],
    rule_test_result: StepPassed | StepFailedError,
    expected_fault: str,
) -> None:
    discovered = SourceChecks(
        checks={check_id: build_rule_document(check_id) for check_id in checks},
        test_directories=(),
    )
    catalog = empty_catalog.model_copy(
        update={"manifest": manifest, "discovered": discovered}
    )
    source = replace(
        fake_source,
        discovered=discovered,
        rule_tests=[
            RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])
        ],
        rule_test_result=rule_test_result,
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=FakeSourceCatalogStore(catalog),
        engine=replace(fake_engine, source=source),
    )

    assert isinstance(result, StepFailedError)
    assert expected_fault in result.messages[0]
