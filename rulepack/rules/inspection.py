import re
from pathlib import Path

from rulepack.config import ConfigError
from rulepack.engine import ToolNotFoundError, run_inspection

RULE_SEVERITY_LINE = re.compile(
    r"^sg: entity\|rule\|(?P<id>.+): finalSeverity=(?P<severity>\w+)$", re.MULTILINE
)
RULE_SUMMARY_LINE = re.compile(
    r"^sg: summary\|rule: effectiveRuleCount=(?P<count>\d+)\b", re.MULTILINE
)


def inspect_rule_severities(
    *, sgconfig: Path, root: Path, enable_all: bool = False
) -> dict[str, str]:
    """The severity of each rule ast-grep loads from `sgconfig`, by ID.

    ast-grep leaves out rule files its ignore files skip. With `enable_all`,
    rules set to off are listed too, each as a warning.
    """
    try:
        result = run_inspection(root=root, sgconfig=sgconfig, enable_all=enable_all)
    except ToolNotFoundError as error:
        raise ConfigError(str(error)) from error
    if result.returncode:
        raise ConfigError(result.stderr.strip())
    severities = {
        match["id"]: match["severity"].lower()
        for match in RULE_SEVERITY_LINE.finditer(result.stderr)
    }
    summary = RULE_SUMMARY_LINE.search(result.stderr)
    if summary is None or int(summary["count"]) != len(severities):
        raise ConfigError(
            "unrecognized ast-grep --inspect output: expected one finalSeverity "
            "line per rule in its effectiveRuleCount summary; this ast-grep "
            f"version may be unsupported:\n{result.stderr.strip()}"
        )
    return severities
