import contextlib
import hashlib
import json
import os
from importlib import metadata
from pathlib import Path

from rulepack.utils import (
    locate_cache_root,
    prune_oldest_files,
    write_text_atomically,
)

from .building import SourceCatalog, load_source_catalog

# Bump when a change to loading or to the models makes stored catalogs wrong.
CATALOG_FORMAT = 1
MAX_CATALOG_ENTRIES = 32


def load_cached_source_catalog(*, root: Path, url: str, commit: str) -> SourceCatalog:
    """`load_source_catalog` of the git source `url` at `commit`, stored for later runs.

    A missing or damaged entry is rebuilt, and the cache never fails the caller.
    """
    path = locate_catalog_path(url=url, commit=commit)
    cached = read_catalog_entry(path)
    if cached is not None:
        with contextlib.suppress(OSError):
            os.utime(path)
        return cached
    catalog = load_source_catalog(root)
    write_catalog_entry(path=path, catalog=catalog)
    return catalog


def locate_catalog_path(*, url: str, commit: str) -> Path:
    # The raw METADATA names the version. `metadata.version` would parse it with
    # `email`, an import that costs more than a cache hit saves.
    release = metadata.distribution("rulepack").read_text("METADATA")
    key = json.dumps([url, commit, release, CATALOG_FORMAT])
    name = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return locate_cache_root() / "catalogs" / f"{name}.json"


def read_catalog_entry(path: Path) -> SourceCatalog | None:
    try:
        digest, _, payload = path.read_bytes().partition(b"\n")
        if digest != hashlib.sha256(payload).hexdigest().encode():
            return None
        return SourceCatalog.model_validate_json(payload)
    except (OSError, ValueError):
        return None


def write_catalog_entry(*, path: Path, catalog: SourceCatalog) -> None:
    """Store `catalog`, unless JSON would change it or the cache cannot be written."""
    with contextlib.suppress(OSError, ValueError):
        payload = catalog.model_dump_json(exclude_unset=True)
        # YAML holds values JSON changes, such as non-string keys and NaN.
        if SourceCatalog.model_validate_json(payload) != catalog:
            return
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomically(path=path, text=f"{digest}\n{payload}")
        prune_oldest_files(
            directory=path.parent, pattern="*.json", keep=MAX_CATALOG_ENTRIES
        )
