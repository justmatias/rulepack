import contextlib
from collections.abc import Callable
from dataclasses import replace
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
    InspectionOutcome,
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
from rulepack.core.models.rules import PackCheck, RuleDocument
from rulepack.core.ports import LintDeps, PackDeps, PhaseObserver
from tests.helpers.pure import build_rule_document

VIRTUAL_ANCHOR = Path(Path(__file__).anchor)


@pytest.fixture
def project_root() -> Path:
    return VIRTUAL_ANCHOR / "workspace"


@pytest.fixture
def local_rules_dir(project_root: Path) -> Path:
    return project_root / "lint" / "rules"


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
        packs: list[str] | None = None,
        source: PackSource | None = None,
        extra_sources: dict[str, PackSource] | None = None,
        pack_overrides: PackOverrides | None = None,
        git_root: Path | EllipsisType | None = ...,
    ) -> ResolvedConfig:
        selected = ["team/core"] if packs is None else packs
        return make_config(
            git_root=git_root,
            values=ProjectConfig(
                packs=[PackReference.parse(ref) for ref in selected],
                sources={
                    "team": source or PathSource(path=project_root / "source"),
                    **(extra_sources or {}),
                },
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
def pack_deps_for(
    *, fake_projects: FakeProjectStore, fake_sources: FakeSourceVcs
) -> Callable[[SourceCatalog], PackDeps]:
    def build(catalog: SourceCatalog) -> PackDeps:
        return PackDeps(
            projects=fake_projects,
            sources=fake_sources,
            catalogs=FakeSourceCatalogStore(catalog),
        )

    return build


@pytest.fixture
def fake_pack_deps(
    *,
    pack_deps_for: Callable[[SourceCatalog], PackDeps],
    listed_catalog: SourceCatalog,
) -> PackDeps:
    return pack_deps_for(listed_catalog)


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
def build_rule_engine(
    *,
    fake_engine: FakeRuleEngine,
    fake_project: FakeLoadedChecks,
    fake_scanner: FakePreparedScanner,
) -> Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]]:
    def build(
        *,
        documents: tuple[tuple[Path, RuleDocument], ...] = (),
        local_severities: InspectionOutcome | Exception | None = None,
        scanner_severities: InspectionOutcome | Exception | None = None,
        user_checks: list[list[RuleDocument]] | None = None,
        has_scanner: bool = True,
    ) -> tuple[FakeRuleEngine, FakeLoadedChecks]:
        resolved_local: InspectionOutcome | Exception = (
            {} if local_severities is None else local_severities
        )
        resolved_scanner: InspectionOutcome | Exception = (
            {} if scanner_severities is None else scanner_severities
        )
        scanner = (
            replace(fake_scanner, severities=resolved_scanner) if has_scanner else None
        )
        project = replace(
            fake_project,
            documents=documents,
            scanner=scanner,
            local_severities=resolved_local,
            opened_calls=[],
        )
        engine = replace(
            fake_engine,
            project=project,
            user_checks=user_checks or [],
        )
        return engine, project

    return build


@pytest.fixture
def build_local_rule_engine(
    *,
    local_rules_dir: Path,
    build_rule_engine: Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]],
) -> Callable[..., tuple[FakeRuleEngine, FakeLoadedChecks]]:
    def build(
        *,
        check_id: str = "sample-error",
        local_severities: InspectionOutcome | Exception | None = None,
        scanner_severities: InspectionOutcome | Exception | None = None,
        user_checks: list[list[RuleDocument]] | None = None,
    ) -> tuple[FakeRuleEngine, FakeLoadedChecks]:
        return build_rule_engine(
            documents=((local_rules_dir / "local.yml", build_rule_document(check_id)),),
            local_severities=local_severities,
            scanner_severities=scanner_severities,
            user_checks=user_checks,
        )

    return build


@pytest.fixture
def pack_checks() -> Callable[..., dict[str, PackCheck]]:
    def build(
        *check_ids: str,
        pack: str = "team/core",
        bodies: dict[str, dict[object, object]] | None = None,
    ) -> dict[str, PackCheck]:
        checks: dict[str, PackCheck] = {}
        for check_id in check_ids:
            document = build_rule_document(check_id)
            if bodies and check_id in bodies:
                document = document.model_copy(
                    update={"body": {**document.body, **bodies[check_id]}}
                )
            checks[check_id] = PackCheck(pack=pack, document=document, commit=None)
        return checks

    return build


@pytest.fixture
def make_source_catalog() -> Callable[..., SourceCatalog]:
    def build(
        *,
        root: Path,
        packs: dict[str, list[str]] | None = None,
        checks: tuple[str, ...] = (),
        private: tuple[str, ...] = (),
    ) -> SourceCatalog:
        return SourceCatalog(
            root=root,
            manifest=Manifest(
                packs={
                    name: ManifestPack(checks=ids)
                    for name, ids in (packs or {}).items()
                },
                private=list(private),
            ),
            discovered=SourceChecks(
                checks={check_id: build_rule_document(check_id) for check_id in checks},
                test_directories=(),
            ),
        )

    return build


@pytest.fixture
def listed_catalog(
    project_root: Path, make_source_catalog: Callable[..., SourceCatalog]
) -> SourceCatalog:
    return make_source_catalog(
        root=project_root,
        packs={"core": ["sample-error"]},
        checks=("sample-error",),
    )
