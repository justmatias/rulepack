from dishka import Container, make_container

from .engine import engine_provider
from .hook import hook_provider
from .lint import lint_provider
from .storage import storage_provider
from .vcs import vcs_provider


def build_container() -> Container:
    """The adapters behind the core ports, built when a command asks for one."""
    return make_container(
        engine_provider, hook_provider, lint_provider, storage_provider, vcs_provider
    )
