import contextlib
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from rulepack.core.models.lint import (
    InspectionOutcome,
    JsonScanResult,
    ScanTarget,
    StepFailedError,
    StepPassed,
    StepSkipped,
    TextScanResult,
)
from rulepack.core.models.packs import SourceChecks
from rulepack.core.models.rules import RuleDocument, RuleTestDocument
from rulepack.core.ports import (
    LoadedChecks,
    LoadedSourceChecks,
    PreparedScanner,
    RuleEngine,
)

from .discovery import (
    discover_checks,
    load_source_checks_root,
    read_source_rule_tests,
)
from .inspection import run_inspection
from .rule_tests import run_checks_rule_tests
from .scan import AstGrepScan
from .sgconfig import ChecksRoot, Sgconfig, list_rule_yaml, read_rule_documents
from .yaml import dump_yaml_all


@dataclass(frozen=True, slots=True)
class AstGrepPreparedScanner(PreparedScanner):
    sgconfig: Path

    def scan_text(self, *, root: Path, target: ScanTarget) -> TextScanResult:
        return AstGrepScan(root=root, sgconfig=self.sgconfig, target=target).run_text()

    def scan_json(self, *, root: Path, target: ScanTarget) -> JsonScanResult:
        return AstGrepScan(root=root, sgconfig=self.sgconfig, target=target).run_json()

    def inspect(self, *, root: Path) -> InspectionOutcome:
        return run_inspection(root=root, sgconfig=self.sgconfig, enable_all=False)


@dataclass(frozen=True, slots=True)
class AstGrepLoadedChecks(LoadedChecks):
    checks_root: ChecksRoot | None
    documents: tuple[tuple[Path, RuleDocument], ...]
    adds_rules: bool

    @property
    def project_checks(self) -> tuple[tuple[Path, RuleDocument], ...]:
        return self.documents

    def inspect_local(self, *, root: Path) -> InspectionOutcome:
        if self.checks_root is None:
            return {}
        with self.checks_root.open_config() as sgconfig:
            return run_inspection(root=root, sgconfig=sgconfig, enable_all=True)

    @contextlib.contextmanager
    def open_scanner(
        self,
        *,
        pack_bodies: Sequence[dict[object, object]],
        user_groups: Sequence[Sequence[dict[object, object]]],
    ) -> Generator[PreparedScanner | None, None, None]:
        if self.adds_rules:
            sgconfig = (
                self.checks_root.sgconfig
                if self.checks_root is not None
                else Sgconfig()
            )
            rule_files = {"rules": [dump_yaml_all(pack_bodies)] if pack_bodies else []}
            if user_groups:
                rule_files["user-rules"] = [
                    dump_yaml_all(group) for group in user_groups
                ]
            source = sgconfig.open_temporary(rule_files=rule_files)
        elif self.checks_root is not None:
            source = self.checks_root.open_config()
        else:
            yield None
            return
        with source as path:
            yield AstGrepPreparedScanner(sgconfig=path)


@dataclass(frozen=True, slots=True)
class AstGrepLoadedSourceChecks(LoadedSourceChecks):
    root: Path
    checks_root: ChecksRoot | None
    discovered: SourceChecks

    @property
    def checks(self) -> SourceChecks:
        return self.discovered

    def read_rule_test_documents(self) -> Iterator[RuleTestDocument]:
        return read_source_rule_tests(
            root=self.root, test_directories=self.discovered.test_directories
        )

    def run_rule_tests(
        self, *, root: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return run_checks_rule_tests(checks_root=self.checks_root, root=root)


class AstGrepEngine(RuleEngine):
    def load_project_checks(
        self, *, checks_dir: Path, adds_rules: bool
    ) -> AstGrepLoadedChecks:
        checks_root = ChecksRoot.load(checks_dir=checks_dir)
        sgconfig = checks_root.sgconfig if checks_root is not None else Sgconfig()
        # With no packs or user rules, ast-grep reads the rule files itself and
        # skips any its `.ignore` lists, so a file only it can skip must not fail
        # here.
        documents = sgconfig.iter_rule_documents(skip_unreadable=not adds_rules)
        return AstGrepLoadedChecks(
            checks_root=checks_root,
            documents=tuple(documents),
            adds_rules=adds_rules,
        )

    def read_user_checks(self, user_rules: Path) -> list[list[RuleDocument]]:
        return [list(read_rule_documents(path)) for path in list_rule_yaml(user_rules)]

    def discover_source_checks(self, *, root: Path) -> AstGrepLoadedSourceChecks:
        checks_root = load_source_checks_root(root)
        return AstGrepLoadedSourceChecks(
            root=root,
            checks_root=checks_root,
            discovered=discover_checks(root=root, checks_root=checks_root),
        )

    def run_local_rule_tests(
        self, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return run_checks_rule_tests(
            checks_root=ChecksRoot.load(checks_dir=checks_dir), root=root
        )
