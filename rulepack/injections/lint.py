# Imports are local to each builder, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from rulepack.core.ports import LintDeps

from .engine import build_rule_engine
from .storage import build_pack_deps
from .vcs import build_workspace_vcs


def build_lint_deps() -> LintDeps:
    from rulepack.adapters.runtime import measure_phase

    return LintDeps(
        packs=build_pack_deps(),
        vcs=build_workspace_vcs(),
        engine=build_rule_engine(),
        observe_phase=measure_phase,
    )
