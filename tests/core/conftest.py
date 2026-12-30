import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakeLoadedSourceChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.runtime import measure_phase
from rulepack.core.models.lint import (
    JsonScanFindings,
    StepFailedError,
    StepPassed,
    TextScanResult,
)
from rulepack.core.models.packs import (
    Manifest,
    ManifestPack,
    SourceCatalog,
    SourceChecks,
)
from rulepack.core.models.rules import PackCheck
from rulepack.core.ports import (
    LintDeps,
    PackDeps,
    RuleEngine,
    SourceCatalogStore,
    WorkspaceVcs,
)
from rulepack.core.verify import check_source_packs
from tests.helpers.integration import write_source
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST, build_rule_document

from .helpers import mark_unlisted_check_private


@pytest.fixture
def lint_deps(
    *, pack_deps: PackDeps, workspace_vcs: WorkspaceVcs, rule_engine: RuleEngine
) -> LintDeps:
    return LintDeps(
        packs=pack_deps,
        vcs=workspace_vcs,
        engine=rule_engine,
        observe_phase=measure_phase,
    )


@pytest.fixture
def fake_scanner() -> FakePreparedScanner:
    return FakePreparedScanner(
        text=TextScanResult(ok=True, stdout="", stderr=""),
        json=JsonScanFindings(findings=[]),
        severities={},
    )


@pytest.fixture
def fake_project(fake_scanner: FakePreparedScanner) -> FakeLoadedChecks:
    return FakeLoadedChecks(documents=(), scanner=fake_scanner)


@pytest.fixture
def fake_source() -> FakeLoadedSourceChecks:
    return FakeLoadedSourceChecks(
        discovered=SourceChecks(checks={}, test_directories=()),
        rule_tests=[],
    )


@pytest.fixture
def fake_engine(
    fake_project: FakeLoadedChecks, fake_source: FakeLoadedSourceChecks
) -> FakeRuleEngine:
    return FakeRuleEngine(project=fake_project, source=fake_source)


@pytest.fixture
def _stub_silent_rule_test_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 3221225781, "", "")
    monkeypatch.setattr(
        "rulepack.adapters.engine.ast_grep.rule_tests.run_tool", lambda **_: completed
    )


@pytest.fixture
def pack_checks() -> Callable[..., dict[str, PackCheck]]:

    def build(*check_ids: str) -> dict[str, PackCheck]:
        return {
            check_id: PackCheck(
                pack="team/core",
                document=build_rule_document(check_id),
                commit=None,
            )
            for check_id in check_ids
        }

    return build


@pytest.fixture
def empty_catalog(tmp_path: Path) -> SourceCatalog:
    return SourceCatalog(
        root=tmp_path,
        manifest=Manifest(),
        discovered=SourceChecks(checks={}, test_directories=()),
    )


@pytest.fixture
def listed_catalog(empty_catalog: SourceCatalog) -> SourceCatalog:
    return empty_catalog.model_copy(
        update={
            "manifest": Manifest(packs={"core": ManifestPack(checks=["sample-error"])}),
            "discovered": SourceChecks(
                checks={"sample-error": build_rule_document("sample-error")},
                test_directories=(),
            ),
        }
    )


@pytest.fixture
def _list_missing_check(source_work: Path) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "core": []})
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "checks = []", 'checks = ["typo-check"]'
        ),
        encoding="utf-8",
    )


@pytest.fixture
def _rename_check_file(source_work: Path) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.rename(check.with_name("different.yaml"))


@pytest.fixture
def _mark_unlisted_check_private(source_work: Path) -> None:
    mark_unlisted_check_private(source_work)


@pytest.fixture
def _export_check_without_tests(source_work: Path) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-error", "sample-warning"]}
    )
    (source_work / "lint" / "rule-tests" / "sample-warning-test.yml").unlink()


@pytest.fixture(
    params=[
        None,
        "_rename_check_file",
        "_split_examples_across_nested_files",
        "_mark_unlisted_check_private",
    ],
    ids=["all-listed", "renamed-file", "split-examples", "private-without-tests"],
)
def _keep_source_valid(request: pytest.FixtureRequest) -> None:
    if request.param:
        request.getfixturevalue(request.param)


@pytest.fixture(
    params=["", "invalid:\n", "invalid: []\n"], ids=["missing", "null", "empty"]
)
def _remove_invalid_examples(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(
        test.read_text(encoding="utf-8").partition("invalid:")[0] + request.param,
        encoding="utf-8",
    )


@pytest.fixture
def _split_examples_across_nested_files(source_work: Path) -> None:
    mark_unlisted_check_private(source_work)
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: sample-warning\nvalid:\n  - 'x = 1'\n---\n"
        "id: sample-error\ninvalid:\n"
        "  - |\n    try:\n        run()\n    except:\n        pass\n",
        encoding="utf-8",
    )


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    try:
        (source_work / "lint" / "rule-tests" / "linked.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def verify_source(
    *,
    source_work: Path,
    catalog_store: SourceCatalogStore,
    rule_engine: RuleEngine,
) -> Callable[[], StepPassed | StepFailedError]:
    return partial(
        check_source_packs,
        root=source_work,
        catalogs=catalog_store,
        engine=rule_engine,
    )


SOURCE_FAULTS = {
    "_list_missing_check": "pack 'source/core' is missing check 'typo-check'",
    "_add_unlisted_check": (
        "check 'sample-warning' is in no pack; list it in a pack or in `private`"
    ),
    "_invert_sgconfig_tests": "sample-error",
    "_invert_disabled_rule_examples": "sample-error",
}


@pytest.fixture(params=list(SOURCE_FAULTS))
def source_fault(request: pytest.FixtureRequest) -> str:
    request.getfixturevalue(request.param)
    return SOURCE_FAULTS[request.param]


@pytest.fixture
def _invert_sgconfig_tests(source_work: Path) -> None:
    custom_tests = source_work / "lint" / "custom-tests"
    custom_tests.mkdir()
    (custom_tests / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n  - testDir: custom-tests\n",
        encoding="utf-8",
    )


@pytest.fixture
def _invert_disabled_rule_examples(source_work: Path) -> None:
    rule_file = source_work / "lint" / "rules" / "sample-error.yml"
    rule_file.write_text(
        rule_file.read_text(encoding="utf-8").replace(
            "severity: error", "severity: off"
        ),
        encoding="utf-8",
    )
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
