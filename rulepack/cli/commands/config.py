import json
import sys
from typing import Annotated

import typer

from rulepack.config import describe_config, resolve_config
from rulepack.rules import describe_rules

Rules = Annotated[
    bool,
    typer.Option("--rules", help="Include the rules resolved for project lint."),
]
JsonOutput = Annotated[
    bool, typer.Option("--json", help="Print the resolved config as JSON.")
]


def describe(*, rules: Rules = False, json_output: JsonOutput = False) -> None:
    """Print the resolved project config (.rulepack.toml) and where each value
    comes from."""
    config = resolve_config()
    description = describe_config(config)
    described_rules = describe_rules(config) if rules else None
    if json_output:
        payload = description.model_dump()
        if described_rules is not None:
            payload["rules"] = [rule.model_dump() for rule in described_rules]
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return
    lines = [
        f"# file: {description.file or 'none (built-in defaults)'}",
        f"# root: {description.root}",
    ]
    lines.extend(
        f"{key} = {json.dumps(setting.value)}  # {setting.source}"
        for key, setting in description.settings.items()
    )
    if described_rules is not None:
        lines.extend(("", "# Rules"))
        for rule in described_rules:
            origin = f"{rule.origin}@{rule.commit}" if rule.commit else rule.origin
            lines.append(f"{rule.id} [{origin}]  {rule.reason or rule.severity}")
        if not described_rules:
            lines.append("(none)")
    sys.stdout.write("\n".join(lines) + "\n")
