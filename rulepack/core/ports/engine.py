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
    """The engine with one set of checks ready to run."""

    @abstractmethod
    def scan_text(self, *, root: Path, target: ScanTarget) -> TextScanResult:
        """The engine's own report of a scan."""
        ...

    @abstractmethod
    def scan_json(self, *, root: Path, target: ScanTarget) -> JsonScanResult:
        """The findings of a scan."""
        ...

    @abstractmethod
    def inspect(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        """The severity of each check the engine loads, by ID.

        With `enable_all`, checks set to off are listed too.
        """
        ...


class LoadedChecks(Protocol):
    """A project's own checks, with their configuration read once."""

    @property
    @abstractmethod
    def project_checks(self) -> tuple[tuple[Path, RuleDocument], ...]:
        """Each check in the project's rule folders, with its file."""
        ...

    @abstractmethod
    def inspect_local(self, *, root: Path, enable_all: bool) -> InspectionOutcome:
        """`PreparedScanner.inspect` with only the project's checks."""
        ...

    @abstractmethod
    def open_scanner(
        self,
        *,
        pack_bodies: Sequence[dict[object, object]],
        user_groups: Sequence[Sequence[dict[object, object]]],
        needs_temporary_config: bool,
    ) -> AbstractContextManager[PreparedScanner | None]:
        """A scanner of the project's checks; None when there are none.

        With `needs_temporary_config`, the pack checks and each group of personal
        rules are added to them, for as long as the context is open. Without it,
        both are ignored and the project's own configuration is used.
        """
        ...


class LoadedSourceChecks(Protocol):
    """A pack source's checks, with their configuration read once."""

    @property
    @abstractmethod
    def checks(self) -> SourceChecks:
        """The source's checks and rule test folders."""
        ...

    @abstractmethod
    def read_rule_test_documents(self) -> Iterator[RuleTestDocument]:
        """Each document of the source's rule tests, read from inside the source."""
        ...

    @abstractmethod
    def run_rule_tests(
        self, *, root: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        """Run the source's rule tests.

        Raises `LintError` when the engine cannot run them.
        """
        ...


class RuleEngine(Protocol):
    """What reads checks and runs them."""

    @abstractmethod
    def load_project_checks(
        self, *, checks_dir: Path, skip_unreadable: bool
    ) -> LoadedChecks:
        """The checks `checks_dir` configures, which may be none.

        With `skip_unreadable`, a rule file that cannot be read is left to the
        engine instead of failing here.
        """
        ...

    @abstractmethod
    def read_user_checks(self, user_rules: Path) -> list[list[RuleDocument]]:
        """The personal rules under `user_rules`, by file."""
        ...

    @abstractmethod
    def discover_source_checks(self, *, root: Path) -> LoadedSourceChecks:
        """The checks of the pack source at `root`, none of them outside it."""
        ...

    @abstractmethod
    def run_local_rule_tests(
        self, *, root: Path, checks_dir: Path
    ) -> StepPassed | StepSkipped | StepFailedError:
        """Run the rule tests in `checks_dir`.

        Raises `LintError` when the engine cannot run them.
        """
        ...
