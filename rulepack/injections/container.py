from dishka import Container, make_container

from .vcs import vcs_provider


def build_container() -> Container:
    """The adapters behind the core ports, built when a command asks for one."""
    return make_container(vcs_provider)
