from abc import abstractmethod
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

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


class PreparedScanner(Protocol):
    """Every method raises `LintError` when the engine cannot run or runs out of time."""

    @abstractmethod
    def scan_text(self, *, root: Path, target: ScanTarget) -> TextScanResult: ...

    @abstractmethod
    def scan_json(self, *, root: Path, target: ScanTarget) -> JsonScanResult: ...

    @abstractmethod
    def inspect(self, *, root: Path) -> InspectionOutcome:
        """The severity of each check the engine loads, by ID.

        Checks set to off are never listed.
        """
        ...


class LoadedChecks(Protocol):
    @property
    @abstractmethod
    def project_checks(self) -> tuple[tuple[Path, RuleDocument], ...]: ...

    @abstractmethod
    def inspect_local(self, *, root: Path) -> InspectionOutcome:
        """The severity of each project check the engine loads, by ID.

        Checks set to off are always listed.

        Raises `LintError` when the engine cannot run or runs out of time.
        """
        ...

    @abstractmethod
    def open_scanner(
        self,
        *,
        pack_bodies: Sequence[dict[object, object]],
        user_groups: Sequence[Sequence[dict[object, object]]],
    ) -> AbstractContextManager[PreparedScanner | None]:
        """A scanner of the project's checks; None when there are none.

        If they were loaded with `adds_rules`, the pack checks and each group of
        personal rules are added to them, for as long as the context is open.
        Otherwise both are ignored and the project's own configuration is used.
        """
        ...


class LoadedSourceChecks(Protocol):
    @property
    @abstractmethod
    def checks(self) -> SourceChecks: ...

    @abstractmethod
    def read_rule_test_documents(self) -> Iterator[RuleTestDocument]:
        """Each document of the source's rule tests, read from inside the source."""
        ...

    @abstractmethod
    def run_rule_tests(
        self, *, root: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        """Run the source's rule tests.

        Raises `LintError` when the engine cannot run them or runs out of time.
        """
        ...


class RuleEngine(Protocol):
    @abstractmethod
    def load_project_checks(
        self, *, checks_dir: Path, adds_rules: bool
    ) -> LoadedChecks:
        """The checks `checks_dir` configures, which may be none.

        `adds_rules` says whether pack checks or personal rules may be added to
        them. Without it, a rule file that cannot be read is left to the engine
        instead of failing here.
        """
        ...

    @abstractmethod
    def read_user_checks(self, user_rules: Path) -> list[list[RuleDocument]]: ...

    @abstractmethod
    def discover_source_checks(self, *, root: Path) -> LoadedSourceChecks:
        """The checks of the pack source at `root`, none of them outside it."""
        ...

    @abstractmethod
    def run_local_rule_tests(
        self, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        """Run the rule tests in `checks_dir`.

        Raises `LintError` when the engine cannot run them or runs out of time.
        """
        ...
