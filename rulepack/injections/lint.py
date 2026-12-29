# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from dishka import Provider, Scope

from rulepack.core.ports import LintPorts, PackPorts, RuleEngine, WorkspaceVcs


def provide_lint_ports(
    *, packs: PackPorts, vcs: WorkspaceVcs, engine: RuleEngine
) -> LintPorts:
    from rulepack.adapters.runtime import measure_phase

    return LintPorts(packs=packs, vcs=vcs, engine=engine, observe_phase=measure_phase)


lint_provider = Provider(scope=Scope.APP)
lint_provider.provide(provide_lint_ports)
