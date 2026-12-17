from pathlib import Path

from rulepack.config import ConfigError
from rulepack.engine import EngineError, ToolNotFoundError, run_inspection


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
