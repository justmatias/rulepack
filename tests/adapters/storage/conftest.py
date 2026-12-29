from collections.abc import Callable
from functools import partial
from importlib import metadata
from pathlib import Path

import pytest

from rulepack.core.models.packs import SourceCatalog
from rulepack.core.ports import SourceCatalogStore
from tests.helpers.integration import make_git_repository, write_config_file


@pytest.fixture(scope="session")
def property_git_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_git_repository(
        tmp_path_factory.mktemp("property-config") / "repository"
    )


@pytest.fixture(scope="session")
def property_write_config(property_git_repository: Path) -> Callable[[str], Path]:
    def write(content: str) -> Path:
        return write_config_file(repository=property_git_repository, content=content)

    return write


@pytest.fixture(
    params=[
        'git = "https://example.invalid/team.git"\nref = "main"\npath = "team"\n',
        "",
        'git = "--no-such-flag-probe"\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = "--no-such-flag-probe"\n',
        'git = "https://example.invalid/team.git"\n',
        'path = "team"\nref = "main"\n',
        'git = ""\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = ""\n',
    ],
    ids=[
        "git-and-path",
        "neither",
        "option-url",
        "option-ref",
        "git-without-ref",
        "path-with-ref",
        "empty-url",
        "empty-ref",
    ],
)
def invalid_source(request: pytest.FixtureRequest) -> str:
    return f"[sources.team]\n{request.param}"


@pytest.fixture
def _hide_git_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report every `.git` as missing: the temporary folder may sit in a checkout."""
    exists = Path.exists

    def exists_unless_git(path: Path) -> bool:
        return path.name != ".git" and exists(path)

    monkeypatch.setattr(Path, "exists", exists_unless_git)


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
def load_cached_source(
    source_work: Path, catalog_store: SourceCatalogStore
) -> Callable[..., SourceCatalog]:
    return partial(
        catalog_store.load_git_catalog,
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
            monkeypatch.setattr("rulepack.adapters.storage.catalog.CATALOG_FORMAT", 0)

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
    monkeypatch.setattr("rulepack.adapters.storage.catalog.MAX_CATALOG_ENTRIES", 2)


@pytest.fixture(params=[("--source", "main"), ("repo", "-topic")], ids=["git", "ref"])
def invalid_source_lock(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    git, ref = request.param
    path = tmp_path / "rulepack.lock"
    commit = "0" * 40
    path.write_text(
        f'[sources.team]\ngit = "{git}"\nref = "{ref}"\ncommit = "{commit}"\n',
        encoding="utf-8",
    )
    return path
