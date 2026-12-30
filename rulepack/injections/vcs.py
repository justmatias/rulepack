# Imports are local to each builder, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from rulepack.core.ports import SourceVcs, WorkspaceVcs


def build_workspace_vcs() -> WorkspaceVcs:
    from rulepack.adapters.vcs import GitWorkspaceAdapter

    return GitWorkspaceAdapter()


def build_source_vcs() -> SourceVcs:
    from rulepack.adapters.vcs import GitSourceAdapter

    return GitSourceAdapter()
