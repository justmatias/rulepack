# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from dishka import Provider, Scope

from rulepack.core.ports import SourceVcs, WorkspaceVcs


def provide_workspace_vcs() -> WorkspaceVcs:
    from rulepack.adapters.vcs import GitWorkspaceAdapter

    return GitWorkspaceAdapter()


def provide_source_vcs() -> SourceVcs:
    from rulepack.adapters.vcs import GitSourceAdapter

    return GitSourceAdapter()


vcs_provider = Provider(scope=Scope.APP)
vcs_provider.provide(provide_workspace_vcs)
vcs_provider.provide(provide_source_vcs)
