import re
import tempfile
from collections import Counter
from pathlib import Path

import yaml

from rulepack.config import ConfigError, ResolvedConfig, StrictModel
from rulepack.engine import ToolNotFoundError, find_tool, run_tool

from .merged_sgconfig import apply_pack_severity, open_lint_sgconfig

RULE_SEVERITY_LINE = re.compile(
    r"^sg: entity\|rule\|(?P<id>.+): finalSeverity=(?P<severity>\w+)$", re.MULTILINE
)
RULE_SUMMARY_LINE = re.compile(
    r"^sg: summary\|rule: effectiveRuleCount=(?P<count>\d+)\b", re.MULTILINE
)


class RuleDescription(StrictModel):
    id: str
    origin: str
    commit: str | None = None
    severity: str | None = None
    reason: str | None = None


def inspect_rule_severities(sgconfig: Path, root: Path) -> dict[str, str]:
    try:
        executable = find_tool("ast-grep")
    except ToolNotFoundError as error:
        raise ConfigError(str(error)) from error
    with tempfile.TemporaryDirectory(prefix="rulepack-inspect-") as empty:
        result = run_tool(
            command=[
                executable,
                "scan",
                "-c",
                str(sgconfig),
                "--inspect",
                "entity",
                empty,
            ],
            root=root,
            capture_output=True,
        )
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


def describe_rules(config: ResolvedConfig) -> list[RuleDescription]:
    try:
        with open_lint_sgconfig(config=config, include_tests=False) as opened:
            severities = (
                inspect_rule_severities(opened.path, config.root) if opened.path else {}
            )
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ConfigError(str(error)) from error
    selection = opened.pack_selection
    overrides = config.values.pack_overrides
    rules = [
        describe_rule(
            check_id=document.id,
            severity=document.body.get("severity"),
            origin=path.relative_to(config.root).as_posix()
            if path.is_relative_to(config.root)
            else str(path),
        )
        for path, document in selection.project_checks
    ]
    rules.extend(
        describe_rule(
            check_id=check_id,
            severity=apply_pack_severity(check.document, overrides).get("severity"),
            origin=check.pack,
            commit=check.commit,
            reason=selection.exclusions.get(check_id),
        )
        for check_id, check in selection.checks.items()
    )
    candidates = Counter(rule.id for rule in rules if rule.reason is None)
    for rule in rules:
        if rule.reason is None:
            severity = severities.get(rule.id)
            if severity is None:
                rule.reason = "skipped during ast-grep rule discovery"
            elif candidates[rule.id] > 1:
                rule.reason = f"ambiguous origin for the active {severity} rule"
            else:
                rule.severity = severity
    return sorted(
        rules, key=lambda rule: (rule.id, rule.reason is not None, rule.origin)
    )


def describe_rule(
    *,
    check_id: str,
    severity: object,
    origin: str,
    commit: str | None = None,
    reason: str | None = None,
) -> RuleDescription:
    if reason is None and severity == "off":
        reason = "disabled by severity: off"
    return RuleDescription(
        id=check_id,
        origin=origin,
        commit=commit,
        reason=reason,
    )
