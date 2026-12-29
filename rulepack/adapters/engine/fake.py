import contextlib
from collections.abc import Iterator, Sequence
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
class FakePreparedScanner(PreparedScanner):
    """A scanner whose results are given."""

    text: TextScanResult
    json: JsonScanResult
    severities: InspectionOutcome

    def scan_text(self, *, root: Path, target: ScanTarget) -> TextScanResult:
        return self.text

    def scan_json(self, *, root: Path, target: ScanTarget) -> JsonScanResult:
        return self.json

    def inspect(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        return self.severities


@dataclass(frozen=True, slots=True)
class FakeLoadedChecks(LoadedChecks):
    """Given project checks, recording what a scanner is opened with."""

    documents: tuple[tuple[Path, RuleDocument], ...]
    loaded: InspectionOutcome
    scanner: PreparedScanner | None
    opened_bodies: list[dict[object, object]] = field(default_factory=list)
    opened_user_groups: list[Sequence[dict[object, object]]] = field(
        default_factory=list
    )

    @property
    def project_checks(self) -> tuple[tuple[Path, RuleDocument], ...]:
        return self.documents

    def inspect_local(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        return self.loaded

    def open_scanner(
        self,
        *,
        pack_bodies: Sequence[dict[object, object]],
        user_groups: Sequence[Sequence[dict[object, object]]],
        needs_temporary_config: bool,
    ) -> contextlib.AbstractContextManager[PreparedScanner | None]:
        self.opened_bodies.extend(pack_bodies)
        self.opened_user_groups.extend(user_groups)
        return contextlib.nullcontext(self.scanner)


@dataclass(frozen=True, slots=True)
class FakeLoadedSourceChecks(LoadedSourceChecks):
    """A pack source whose checks and rule test results are given."""

    discovered: SourceChecks
    rule_tests: list[RuleTestDocument]
    tested: StepPassed | StepSkipped | StepFailedError

    @property
    def checks(self) -> SourceChecks:
        return self.discovered

    def read_rule_test_documents(self) -> Iterator[RuleTestDocument]:
        return iter(self.rule_tests)

    def run_rule_tests(
        self, *, root: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return self.tested


@dataclass(frozen=True, slots=True)
class FakeRuleEngine(RuleEngine):
    """An engine that reads nothing and returns what it was given."""

    project: LoadedChecks
    source: LoadedSourceChecks
    user_checks: list[list[RuleDocument]] = field(default_factory=list)
    local_tests: dict[Path, StepPassed | StepSkipped | StepFailedError] = field(
        default_factory=dict
    )

    def load_project_checks(
        self, *, checks_dir: Path, skip_unreadable: bool
    ) -> LoadedChecks:
        return self.project

    def read_user_checks(self, user_rules: Path) -> list[list[RuleDocument]]:
        return self.user_checks

    def discover_source_checks(self, *, root: Path) -> LoadedSourceChecks:
        return self.source

    def run_local_rule_tests(
        self, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        return self.local_tests[checks_dir]
