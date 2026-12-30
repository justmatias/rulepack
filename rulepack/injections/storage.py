# Imports are local to each builder, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from rulepack.core.ports import PackPorts, ProjectStore, SourceCatalogStore

from .engine import build_rule_engine
from .vcs import build_source_vcs


def build_project_store() -> ProjectStore:
    from rulepack.adapters.storage import FilesystemProjectStore

    return FilesystemProjectStore()


def build_catalog_store() -> SourceCatalogStore:
    from rulepack.adapters.storage import FilesystemCatalogStore

    return FilesystemCatalogStore(load_engine=build_rule_engine)


def build_pack_ports() -> PackPorts:
    return PackPorts(
        projects=build_project_store(),
        sources=build_source_vcs(),
        catalogs=build_catalog_store(),
    )
