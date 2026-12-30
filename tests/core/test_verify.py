from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import FakeLoadedSourceChecks, FakeRuleEngine
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import StepFailedError, StepPassed, StepSkipped
from rulepack.core.models.packs import SourceCatalog
from rulepack.core.models.rules import RuleTestDocument
from rulepack.core.ports import PackDeps
from rulepack.core.verify import check_source_packs, run_local_rule_tests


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
    monkeypatch: pytest.MonkeyPatch,
    outcome: StepPassed | StepSkipped | StepFailedError,
) -> None:
    config = make_config()
    engine = replace(fake_engine, local_rule_test_result=outcome)
    calls: list[tuple[Path, Path]] = []
    run_rule_tests = FakeRuleEngine.run_local_rule_tests

    def record(
        self: FakeRuleEngine, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        calls.append((root, checks_dir))
        return run_rule_tests(self, root=root, checks_dir=checks_dir)

    monkeypatch.setattr(FakeRuleEngine, "run_local_rule_tests", record)

    result = run_local_rule_tests(config=config, engine=engine)

    assert result == outcome
    assert calls == [(config.root, config.checks_dir)]


@pytest.mark.parametrize(
    ("packs", "private", "checks", "rule_tests"),
    [
        pytest.param(
            {"python-core": ["sample-error"]},
            (),
            ("sample-error",),
            [RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])],
            id="all-listed",
        ),
        pytest.param(
            {"python-core": ["sample-error"]},
            ("sample-warning",),
            ("sample-error", "sample-warning"),
            [
                RuleTestDocument(id="sample-warning", valid=["good"]),
                RuleTestDocument(id="sample-error", valid=["good"]),
                RuleTestDocument(id="sample-error", invalid=["bad"]),
            ],
            id="split-examples-and-private-without-tests",
        ),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_source_checks_pass_when_the_source_is_valid(
    *,
    project_root: Path,
    make_source_catalog: Callable[..., SourceCatalog],
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    packs: dict[str, list[str]],
    private: tuple[str, ...],
    checks: tuple[str, ...],
    rule_tests: list[RuleTestDocument],
) -> None:
    catalog = make_source_catalog(
        root=project_root, packs=packs, checks=checks, private=private
    )
    source = replace(
        fake_source,
        discovered=catalog.discovered,
        rule_tests=rule_tests,
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=pack_deps_for(catalog).catalogs,
        engine=replace(fake_engine, source=source),
    )

    assert result == StepPassed()


def test_source_checks_pass_when_rule_tests_are_skipped(
    *,
    project_root: Path,
    make_source_catalog: Callable[..., SourceCatalog],
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    catalog = make_source_catalog(root=project_root, packs={"empty": []})
    source = replace(
        fake_source,
        discovered=catalog.discovered,
        rule_test_result=StepSkipped(reason="no rule tests"),
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=pack_deps_for(catalog).catalogs,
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
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_source_checks_name_the_side_when_one_side_is_missing(
    *,
    listed_catalog: SourceCatalog,
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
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
        catalogs=pack_deps_for(listed_catalog).catalogs,
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(
        messages=[
            f"check 'sample-error' has no {missing_side} example in the rule tests"
        ]
    )


def test_source_checks_name_both_sides_when_a_check_has_no_tests(
    *,
    project_root: Path,
    make_source_catalog: Callable[..., SourceCatalog],
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
) -> None:
    catalog = make_source_catalog(
        root=project_root,
        packs={"python-core": ["sample-error", "sample-warning"]},
        checks=("sample-error", "sample-warning"),
    )
    source = replace(
        fake_source,
        discovered=catalog.discovered,
        rule_tests=[
            RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])
        ],
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=pack_deps_for(catalog).catalogs,
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(
        messages=[
            "check 'sample-warning' has no valid example in the rule tests",
            "check 'sample-warning' has no invalid example in the rule tests",
        ]
    )


@pytest.mark.parametrize(
    ("packs", "checks", "rule_test_result", "expected_fault"),
    [
        pytest.param(
            {"python-core": ["sample-error"], "core": ["typo-check"]},
            ("sample-error",),
            StepPassed(),
            "pack 'workspace/core' is missing check 'typo-check'",
            id="missing-check",
        ),
        pytest.param(
            {"python-core": ["sample-error"]},
            ("sample-error", "sample-warning"),
            StepPassed(),
            "check 'sample-warning' is in no pack; list it in a pack or in `private`",
            id="unlisted-check",
        ),
        pytest.param(
            {"python-core": ["sample-error"]},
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
    project_root: Path,
    make_source_catalog: Callable[..., SourceCatalog],
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
    fake_engine: FakeRuleEngine,
    fake_source: FakeLoadedSourceChecks,
    packs: dict[str, list[str]],
    checks: tuple[str, ...],
    rule_test_result: StepPassed | StepFailedError,
    expected_fault: str,
) -> None:
    catalog = make_source_catalog(root=project_root, packs=packs, checks=checks)
    source = replace(
        fake_source,
        discovered=catalog.discovered,
        rule_tests=[
            RuleTestDocument(id="sample-error", valid=["good"], invalid=["bad"])
        ],
        rule_test_result=rule_test_result,
    )

    result = check_source_packs(
        root=catalog.root,
        catalogs=pack_deps_for(catalog).catalogs,
        engine=replace(fake_engine, source=source),
    )

    assert result == StepFailedError(messages=[expected_fault])
