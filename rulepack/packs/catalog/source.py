from pathlib import Path

from rulepack.core.models.packs import SourceCatalog
from rulepack.core.ports import RuleEngine
from rulepack.core.shared import CommitHash

from .manifest import read_manifest


def load_source_catalog(
    *, root: Path, engine: RuleEngine, commit: CommitHash | None = None
) -> SourceCatalog:
    """The packs.toml and discovered checks of the source checked out at `root`."""
    return SourceCatalog(
        root=root,
        manifest=read_manifest(root),
        discovered=engine.discover_source_checks(root=root).checks,
        commit=commit,
    )
