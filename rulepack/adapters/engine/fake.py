import contextlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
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


@dataclass(frozen=True, slots=True)
class OpenedScannerCall:
    pack_bodies: list[dict[object, object]]
    user_groups: list[list[dict[object, object]]]
    needs_temporary_config: bool


@dataclass(frozen=True, slots=True)
class FakePreparedScanner(PreparedScanner):
    text: TextScanResult
    json: JsonScanResult
    severities: InspectionOutcome | Exception
    scan_error: Exception | None = None
    scanned_targets: list[ScanTarget] = field(default_factory=list)

    def scan_text(self, *, root: Path, target: ScanTarget) -> TextScanResult:
        self.scanned_targets.append(target)
        if self.scan_error is not None:
            raise self.scan_error
        return self.text

    def scan_json(self, *, root: Path, target: ScanTarget) -> JsonScanResult:
        self.scanned_targets.append(target)
        if self.scan_error is not None:
            raise self.scan_error
        return self.json

    def inspect(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        if isinstance(self.severities, Exception):
            raise self.severities
        return self.severities


@dataclass(frozen=True, slots=True)
class FakeLoadedChecks(LoadedChecks):
    documents: tuple[tuple[Path, RuleDocument], ...]
    scanner: PreparedScanner | None
    local_severities: InspectionOutcome | Exception = field(default_factory=dict)
    opened_calls: list[OpenedScannerCall] = field(default_factory=list)

    @property
    def project_checks(self) -> tuple[tuple[Path, RuleDocument], ...]:
        return self.documents

    def inspect_local(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        if isinstance(self.local_severities, Exception):
            raise self.local_severities
        return self.local_severities

    def open_scanner(
        self,
        *,
        pack_bodies: Sequence[dict[object, object]],
        user_groups: Sequence[Sequence[dict[object, object]]],
        needs_temporary_config: bool,
    ) -> contextlib.AbstractContextManager[PreparedScanner | None]:
        self.opened_calls.append(
            OpenedScannerCall(
                pack_bodies=list(pack_bodies),
                user_groups=[list(group) for group in user_groups],
                needs_temporary_config=needs_temporary_config,
            )
        )
        return contextlib.nullcontext(self.scanner)


@dataclass(frozen=True, slots=True)
class FakeLoadedSourceChecks(LoadedSourceChecks):
    discovered: SourceChecks
    rule_tests: list[RuleTestDocument]
    rule_test_result: StepPassed | StepSkipped | StepFailedError = field(
        default_factory=StepPassed
    )

    @property
    def checks(self) -> SourceChecks:
        return self.discovered

    def read_rule_test_documents(self) -> Iterator[RuleTestDocument]:
        return iter(self.rule_tests)

    def run_rule_tests(
        self, *, root: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return self.rule_test_result


@dataclass(frozen=True, slots=True)
class FakeRuleEngine(RuleEngine):
    project: LoadedChecks
    source: LoadedSourceChecks
    user_checks: list[list[RuleDocument]] = field(default_factory=list)
    local_rule_test_result: StepPassed | StepSkipped | StepFailedError = field(
        default_factory=StepPassed
    )
    projects_by_dir: Mapping[Path, LoadedChecks] = field(default_factory=dict)

    def load_project_checks(
        self, *, checks_dir: Path, skip_unreadable: bool
    ) -> LoadedChecks:
        return self.projects_by_dir.get(checks_dir, self.project)

    def read_user_checks(self, user_rules: Path) -> list[list[RuleDocument]]:
        return self.user_checks

    def discover_source_checks(self, *, root: Path) -> LoadedSourceChecks:
        return self.source

    def run_local_rule_tests(
        self, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return self.local_rule_test_result
