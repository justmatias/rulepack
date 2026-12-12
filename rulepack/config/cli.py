import argparse
import json
import sys
from pathlib import Path
from typing import NotRequired, TypedDict

from rulepack.lint import describe_rules

from .project_paths import CONFIG_FILE_NAME
from .resolve import resolve_config
from .settings import ResolvedConfig


class SettingDescription(TypedDict):
    value: object
    source: str


class ConfigDescription(TypedDict):
    file: str | None
    root: str
    settings: dict[str, SettingDescription]
    rules: NotRequired[list[dict[str, object]]]


def display_value(value: object, root: Path) -> object:
    if isinstance(value, list):
        return [display_value(item, root) for item in value]
    if isinstance(value, dict):
        return {key: display_value(item, root) for key, item in value.items()}
    if isinstance(value, Path):
        return (
            value.relative_to(root).as_posix()
            if value.is_relative_to(root)
            else str(value)
        )
    return value


def describe(config: ResolvedConfig) -> ConfigDescription:
    values = config.values.model_dump()
    settings: dict[str, SettingDescription] = {}
    for key, source in config.sources.items():
        value = values
        for name in key.split("."):
            value = value[name]
        settings[key] = {"value": display_value(value, config.root), "source": source}
    return {
        "file": str(config.file) if config.file else None,
        "root": str(config.root),
        "settings": settings,
    }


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
    description = describe(config)
    rules = describe_rules(config) if arguments.rules else None
    if arguments.json:
        if rules is not None:
            description["rules"] = [rule.model_dump() for rule in rules]
        sys.stdout.write(json.dumps(description, indent=2) + "\n")
        return 0
    lines = [
        f"# file: {description['file'] or 'none (built-in defaults)'}",
        f"# root: {description['root']}",
    ]
    lines.extend(
        f"{key} = {json.dumps(setting['value'])}  # {setting['source']}"
        for key, setting in description["settings"].items()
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
