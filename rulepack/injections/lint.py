# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from rulepack.core.ports import LintPorts

from .engine import build_rule_engine
from .storage import build_pack_ports
from .vcs import build_workspace_vcs


def build_lint_ports() -> LintPorts:
    from rulepack.adapters.runtime import measure_phase

    return LintPorts(
        packs=build_pack_ports(),
        vcs=build_workspace_vcs(),
        engine=build_rule_engine(),
        observe_phase=measure_phase,
    )
