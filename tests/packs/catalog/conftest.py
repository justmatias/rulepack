from collections.abc import Callable
from functools import partial
from importlib import metadata
from pathlib import Path

import pytest

from rulepack.packs.catalog import cache, load_cached_source_catalog
from rulepack.packs.catalog.building import SourceCatalog


@pytest.fixture
def _link_source_sgconfig_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside.yml"
    outside.write_text("ruleDirs: [rules]", encoding="utf-8")
    try:
        (source_work / "lint" / "sgconfig.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def _link_manifest_outside(tmp_path: Path, source_work: Path) -> None:
    manifest = source_work / "packs.toml"
    outside = manifest.rename(tmp_path / "outside-packs.toml")
    try:
        manifest.symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def _link_manifest_to_itself(source_work: Path) -> None:
    manifest = source_work / "packs.toml"
    manifest.unlink()
    try:
        manifest.symlink_to(manifest)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def load_cached_source(source_work: Path) -> Callable[..., SourceCatalog]:
    return partial(
        load_cached_source_catalog,
        root=source_work,
        url="https://example.invalid/source.git",
        commit="a" * 40,
    )


@pytest.fixture
def write_broken_source_rule(source_work: Path) -> Callable[[], None]:
    rule = source_work / "lint" / "rules" / "sample-error.yml"

    def write() -> None:
        rule.write_text("id: [unclosed\n", encoding="utf-8")

    return write


@pytest.fixture(params=["version", "format"])
def change_catalog_key(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    def change() -> None:
        if request.param == "version":
            monkeypatch.setattr(
                metadata.PathDistribution,
                "read_text",
                lambda _distribution, _name: "Version: 0.0.0+other",
            )
        else:
            monkeypatch.setattr(cache, "CATALOG_FORMAT", cache.CATALOG_FORMAT + 1)

    return change


@pytest.fixture(
    params=[
        "{1: one}",
        "{key: .nan}",
        "{key: !!binary /w==}",
        "{key: !!set {one}}",
        "&loop {key: *loop}",
    ],
    ids=["int-key", "nan", "bytes", "set", "recursive"],
)
def _write_unstorable_metadata(
    request: pytest.FixtureRequest, source_work: Path
) -> None:
    """Add metadata to the source's rule that JSON cannot hold as YAML read it."""
    rule = source_work / "lint" / "rules" / "sample-error.yml"
    with rule.open("a", encoding="utf-8") as stream:
        stream.write(f"metadata: {request.param}\n")


@pytest.fixture
def _keep_two_catalog_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cache, "MAX_CATALOG_ENTRIES", 2)
