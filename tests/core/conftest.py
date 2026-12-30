import contextlib
from collections.abc import Callable
from pathlib import Path
from types import EllipsisType

import pytest

from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakeLoadedSourceChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.storage.fake import FakeProjectStore, FakeSourceCatalogStore
from rulepack.adapters.vcs.fake import FakeSourceVcs, FakeWorkspaceVcs
from rulepack.core.models.config import (
    CONFIG_FILE_NAME,
    LOCK_FILE_NAME,
    PackOverrides,
    PackReference,
    PackSource,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
)
from rulepack.core.models.lint import (
    ChangedLines,
    EmptySelection,
    JsonScanFindings,
    TextScanResult,
)
from rulepack.core.models.packs import (
    Manifest,
    ManifestPack,
    SourceCatalog,
    SourceChecks,
    SourceRefs,
)
from rulepack.core.models.rules import PackCheck
from rulepack.core.ports import LintDeps, PackDeps, PhaseObserver
from tests.helpers.pure import build_rule_document

VIRTUAL_ANCHOR = Path(Path(__file__).anchor)


@pytest.fixture
def project_root() -> Path:
    return VIRTUAL_ANCHOR / "workspace"


@pytest.fixture
def fake_home() -> Path:
    return VIRTUAL_ANCHOR / "home"


@pytest.fixture
def make_config(project_root: Path) -> Callable[..., ResolvedConfig]:
    def build(
        *,
        root: Path | None = None,
        git_root: Path | EllipsisType | None = ...,
        file: Path | EllipsisType | None = ...,
        values: ProjectConfig | None = None,
    ) -> ResolvedConfig:
        target = project_root if root is None else root
        resolved_git_root = target if isinstance(git_root, EllipsisType) else git_root
        resolved_file = (
            target / CONFIG_FILE_NAME if isinstance(file, EllipsisType) else file
        )
        return ResolvedConfig(
            root=target,
            git_root=resolved_git_root,
            file=resolved_file,
            lock_file=target / LOCK_FILE_NAME,
            values=values or ProjectConfig(),
        )

    return build


@pytest.fixture
def observe_phase() -> PhaseObserver:
    return lambda _phase: contextlib.nullcontext()


@pytest.fixture
def make_team_config(
    project_root: Path, make_config: Callable[..., ResolvedConfig]
) -> Callable[..., ResolvedConfig]:
    def build(
        *,
        pack: str = "team/core",
        source: PackSource | None = None,
        pack_overrides: PackOverrides | None = None,
        git_root: Path | EllipsisType | None = ...,
    ) -> ResolvedConfig:
        return make_config(
            git_root=git_root,
            values=ProjectConfig(
                packs=[PackReference.parse(pack)],
                sources={"team": source or PathSource(path=project_root / "source")},
                pack_overrides=pack_overrides or PackOverrides(),
            ),
        )

    return build


@pytest.fixture
def fake_projects(
    project_root: Path, make_config: Callable[..., ResolvedConfig]
) -> FakeProjectStore:
    return FakeProjectStore(configs={project_root: make_config()})


@pytest.fixture
def fake_vcs() -> FakeWorkspaceVcs:
    return FakeWorkspaceVcs(changes=EmptySelection(), changed_lines=ChangedLines())


@pytest.fixture
def fake_sources(project_root: Path) -> FakeSourceVcs:
    return FakeSourceVcs(
        refs=SourceRefs(branches={"main"}, tags={"v1.0.0", "v1.1.0"}),
        commits={"v1.0.0": "0" * 40, "v1.1.0": "1" * 40},
        root=project_root / "source",
    )


@pytest.fixture
def fake_pack_deps(
    *,
    fake_projects: FakeProjectStore,
    fake_sources: FakeSourceVcs,
    listed_catalog: SourceCatalog,
) -> PackDeps:
    return PackDeps(
        projects=fake_projects,
        sources=fake_sources,
        catalogs=FakeSourceCatalogStore(listed_catalog),
    )


@pytest.fixture
def fake_lint_deps(
    *,
    fake_pack_deps: PackDeps,
    fake_vcs: FakeWorkspaceVcs,
    fake_engine: FakeRuleEngine,
    observe_phase: PhaseObserver,
) -> LintDeps:
    return LintDeps(
        packs=fake_pack_deps,
        vcs=fake_vcs,
        engine=fake_engine,
        observe_phase=observe_phase,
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
def empty_catalog(project_root: Path) -> SourceCatalog:
    return SourceCatalog(
        root=project_root,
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
