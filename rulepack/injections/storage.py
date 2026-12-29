# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from dishka import Provider, Scope

from rulepack.core.ports import (
    PackPorts,
    ProjectStore,
    SourceCatalogStore,
    SourceVcs,
)

from .engine import provide_rule_engine


def provide_project_store() -> ProjectStore:
    from rulepack.adapters.storage import FilesystemProjectStore

    return FilesystemProjectStore()


def provide_catalog_store() -> SourceCatalogStore:
    from rulepack.adapters.storage import FilesystemCatalogStore

    return FilesystemCatalogStore(load_engine=provide_rule_engine)


def provide_pack_ports(
    *, projects: ProjectStore, sources: SourceVcs, catalogs: SourceCatalogStore
) -> PackPorts:
    return PackPorts(projects=projects, sources=sources, catalogs=catalogs)


storage_provider = Provider(scope=Scope.APP)
storage_provider.provide(provide_project_store)
storage_provider.provide(provide_catalog_store)
storage_provider.provide(provide_pack_ports)
