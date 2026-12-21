import logging
import sys
from pathlib import Path

from pydantic import ValidationError

from rulepack.config import PathSource
from rulepack.engine import (
    INVALID_SARIF_MESSAGE,
    EngineError,
    SarifLog,
    SarifScanResult,
    write_sarif_report,
)
from rulepack.lint.models import LintError, StepResult
from rulepack.lint.selection import ScanSelection
from rulepack.utils import write_to_stream

from .models import LintRun
from .verdict import judge_scan

logger = logging.getLogger(__name__)


def finish_sarif_scan(result: SarifScanResult, sarif_path: Path) -> StepResult:
    """Keep a valid native report; fail on an engine error or any result."""
    write_to_stream(sys.stderr, result.stderr)
    outcome = result.outcome
    if isinstance(outcome, EngineError):
        logger.error("lint: scan: %s", INVALID_SARIF_MESSAGE)
        return judge_scan(outcome)
    write_sarif_report(sarif_path, result.document)
    for finding in outcome:
        logger.error(
            "lint: scan: %s:%s: %s[%s] %s",
            finding.file,
            finding.line,
            finding.severity,
            finding.rule,
            finding.message,
        )
    return judge_scan(outcome)


def validate_sarif_destination(
    *, destination: Path, run: LintRun, user_rules: Path | None
) -> None:
    """Refuse a SARIF destination that would replace or add to the lint inputs."""
    config = run.config
    target = destination.resolve()
    input_files = {
        "a selected file": run.selection.files or [],
        "the project config": [config.file] if config.file else [],
        "the lock file": [config.lock_file],
    }
    for description, paths in input_files.items():
        if any(target == path.resolve() for path in paths):
            raise LintError(f"SARIF destination '{destination}' is {description}")
    rule_folders = [
        config.checks_dir,
        *(
            source.path
            for source in config.values.sources.values()
            if isinstance(source, PathSource)
        ),
        *([user_rules] if user_rules else []),
    ]
    for folder in rule_folders:
        if target.is_relative_to(folder.resolve()):
            raise LintError(
                f"SARIF destination '{destination}' is inside the rule folder "
                f"'{folder}'"
            )
    if not target.is_file():
        return
    try:
        SarifLog.model_validate_json(target.read_bytes())
    except ValidationError as error:
        raise LintError(
            f"SARIF destination '{destination}' exists and is not a SARIF report"
        ) from error


def prepare_sarif_destination(
    *, destination: Path, run: LintRun, user_rules: Path | None
) -> None:
    """Validate static inputs and remove a stale report before packs load.

    The selected-file check waits until after rule-language filtering.
    """
    validate_sarif_destination(
        destination=destination,
        run=run.model_copy(update={"selection": ScanSelection()}),
        user_rules=user_rules,
    )
    if destination.resolve() not in (run.selection.files or []):
        remove_stale_sarif_report(destination)


def remove_stale_sarif_report(destination: Path) -> None:
    """Remove an earlier report, so a scan that fails leaves none to upload."""
    try:
        destination.unlink(missing_ok=True)
    except OSError as error:
        raise LintError(
            f"cannot remove SARIF destination '{destination}': {error}"
        ) from error
