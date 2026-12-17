import argparse
import json
import sys
from pathlib import Path

from rulepack.config import CONFIG_FILE_NAME, describe_config, resolve_config
from rulepack.rules import describe_rules


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rulepack config",
        description=(
            f"Print the resolved project config ({CONFIG_FILE_NAME}) and where "
            "each value comes from."
        ),
    )
    parser.add_argument("--checks-dir", type=Path)
    parser.add_argument(
        "--rules",
        action="store_true",
        help="Include the rules resolved for project lint.",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print the resolved config as JSON."
    )
    arguments = parser.parse_args(argv)

    config = resolve_config(checks_dir=arguments.checks_dir)
    description = describe_config(config)
    rules = describe_rules(config) if arguments.rules else None
    if arguments.json:
        payload = description.model_dump()
        if rules is not None:
            payload["rules"] = [rule.model_dump() for rule in rules]
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return 0
    lines = [
        f"# file: {description.file or 'none (built-in defaults)'}",
        f"# root: {description.root}",
    ]
    lines.extend(
        f"{key} = {json.dumps(setting.value)}  # {setting.source}"
        for key, setting in description.settings.items()
    )
    if rules is not None:
        lines.extend(("", "# Rules"))
        for rule in rules:
            origin = f"{rule.origin}@{rule.commit}" if rule.commit else rule.origin
            lines.append(f"{rule.id} [{origin}]  {rule.reason or rule.severity}")
        if not rules:
            lines.append("(none)")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0
