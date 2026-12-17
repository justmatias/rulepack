import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from rulepack.config import ConfigError, ResolvedConfig
from rulepack.engine import ToolNotFoundError

from .models import LintError, StepResult, StepRun

logger = logging.getLogger(__name__)


def write_to_stream(stream: TextIO, output: str) -> None:
    encoding = stream.encoding or "utf-8"
    stream.write(output.encode(encoding, errors="backslashreplace").decode(encoding))


def describe_missing_local_checks(run: StepRun) -> str:
    relative = os.path.relpath(run.config.values.checks_dir, run.config.root)
    return f"no local checks in {Path(relative).as_posix()}/"


def list_relative_fixtures(config: ResolvedConfig) -> list[str]:
    return [
        Path(os.path.relpath(path, config.root)).as_posix()
        for path in config.values.fixtures.invalid
    ]


def run_step[Run: StepRun](
    *,
    command: str,
    name: str,
    run: Run,
    action: Callable[[Run], StepResult],
) -> StepResult:
    logger.info("%s: running %s", command, name)
    try:
        return action(run)
    except (LintError, ConfigError, ToolNotFoundError) as error:
        logger.error("%s: %s: %s", command, name, error)
        return StepResult(ok=False, messages=[str(error)])
