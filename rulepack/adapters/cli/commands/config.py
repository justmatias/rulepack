import json
from typing import Annotated

import typer

from rulepack.adapters.runtime import measure_phase
from rulepack.core.models.config import ConfigDescription, ResolvedConfig
from rulepack.core.models.rules import RuleDescription
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import PackPorts, ProjectStore, RuleEngine
from rulepack.core.rules import describe_rules
from rulepack.injections import build_container

# Intra-package import within adapters/cli (absolute import is a deep import).
# ast-grep-ignore: no-parent-relative-import
from ..output import write_json_output, write_output

Rules = Annotated[
    bool,
    typer.Option("--rules", help="Include the rules resolved for project lint."),
]
ConfigJsonOutput = Annotated[
    bool, typer.Option("--json", help="Print the resolved config as JSON.")
]


def describe_project_rules(
    *, config: ResolvedConfig, ports: PackPorts, engine: RuleEngine
) -> list[RuleDescription]:
    with measure_phase("packs"):
        checks = load_pack_checks(config=config, ports=ports)
    return describe_rules(
        config=config, checks=checks, engine=engine, observe_phase=measure_phase
    )


def describe(*, rules: Rules = False, json_output: ConfigJsonOutput = False) -> None:
    """Print the resolved project config (.rulepack.toml)."""
    container = build_container()
    config = container.get(ProjectStore).resolve_config()
    description = ConfigDescription.from_config(config)
    described_rules = (
        describe_project_rules(
            config=config,
            ports=container.get(PackPorts),
            engine=container.get(RuleEngine),
        )
        if rules
        else None
    )
    if json_output:
        payload = description.model_dump()
        if described_rules is not None:
            payload["rules"] = [rule.model_dump() for rule in described_rules]
        write_json_output(payload, indent=2)
        return
    lines = [
        f"# file: {description.file or 'none (built-in defaults)'}",
        f"# root: {description.root}",
    ]
    lines.extend(
        f"{key} = {json.dumps(value)}" for key, value in description.settings.items()
    )
    if described_rules is not None:
        lines.extend(("", "# Rules"))
        for rule in described_rules:
            origin = f"{rule.origin}@{rule.commit}" if rule.commit else rule.origin
            lines.append(f"{rule.id} [{origin}]  {rule.reason or rule.severity}")
        if not described_rules:
            lines.append("(none)")
    write_output("\n".join(lines) + "\n")
