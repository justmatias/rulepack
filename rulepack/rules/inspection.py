from pathlib import Path

from rulepack.config import ConfigError
from rulepack.engine import (
    EngineError,
    ToolNotFoundError,
    run_file_inspection,
    run_inspection,
)


def inspect_rule_severities(
    *, sgconfig: Path, root: Path, enable_all: bool = False
) -> dict[str, str]:
    """The severity of each rule ast-grep loads from `sgconfig`, by ID.

    ast-grep leaves out rule files its ignore files skip. With `enable_all`,
    rules set to off are listed too, each as a warning.
    """
    try:
        outcome = run_inspection(root=root, sgconfig=sgconfig, enable_all=enable_all)
    except ToolNotFoundError as error:
        raise ConfigError(str(error)) from error
    if isinstance(outcome, EngineError):
        raise ConfigError("\n".join(outcome.messages))
    return outcome


def keep_scanned_files(
    *, sgconfig: Path | None, root: Path, files: list[Path]
) -> list[Path]:
    """The files at least one rule applies to, or all of them when ast-grep cannot say."""
    if sgconfig is None or not files:
        return files
    try:
        outcome = run_file_inspection(root=root, sgconfig=sgconfig, files=files)
    except ToolNotFoundError:
        return files
    if isinstance(outcome, EngineError):
        return files
    return [path for path in files if path in outcome]
