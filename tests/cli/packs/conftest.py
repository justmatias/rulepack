import subprocess
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from tests import publish_source, read_head_commit, run_git
from tests.packs.helpers import UnbuildablePack, append_git_sources


@pytest.fixture(
    params=[([], {"other"}), ([], {"team", "other"}), (["team"], set())],
    ids=["remove-one", "remove-all", "named-update"],
)
def update_case(request: pytest.FixtureRequest) -> tuple[list[str], set[str]]:
    return request.param


@pytest.fixture
def _lock_two_sources(
    *,
    consumer: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = consumer / ".rulepack.toml"
    original = config.read_text()
    config.write_text(
        original + f'\n[sources.other]\ngit = "{source_url}"\nref = "main"\n'
    )
    pinned = run_rulepack("packs", "lock", working_directory=consumer)
    assert pinned.returncode == 0, pinned.stderr
    config.write_text(original)


@pytest.fixture
def _evict_cached_source(
    *,
    lock_text: str,  # pylint: disable=unused-argument  # lock populates the cache first
    cache_directory: Path,
    tmp_path: Path,
) -> None:
    cache_directory.rename(tmp_path / "evicted-cache")


@pytest.fixture
def _push_new_source_commit(
    *,
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, tmp_path / "source.git")


@pytest.fixture
def _rewrite_source_history(
    *,
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    """Force-push main to a new root commit, so no ref points at the locked one."""
    run_git(source_work, "checkout", "--quiet", "--orphan", "rewritten")
    run_git(source_work, "commit", "--quiet", "-m", "rewritten")
    run_git(source_work, "push", "--quiet", "--force", "origin", "rewritten:main")
    run_git(tmp_path / "source.git", "config", "pack.allowPackReuse", "false")


@pytest.fixture
def _write_tag_object_to_lock(
    *, locked_consumer: Path, lock_text: str, source_work: Path
) -> None:
    """Pin the id of a tag object, which is not the id of the commit it names."""
    run_git(source_work, "tag", "--annotate", "v1.0.0", "-m", "v1.0.0")
    run_git(source_work, "push", "--quiet", "origin", "v1.0.0")
    tag_object = run_git(source_work, "rev-parse", "v1.0.0").strip()
    (locked_consumer / "rulepack.lock").write_text(
        lock_text.replace(read_head_commit(source_work), tag_object), encoding="utf-8"
    )


@pytest.fixture(
    params=[["update"], ["update", "--dry-run"], ["upgrade"], ["upgrade", "--dry-run"]],
    ids=" ".join,
)
def pin_moving_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[["team"], ["--dry-run", "team"]], ids=" ".join)
def named_update_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[["other"], ["--dry-run", "other"]], ids=" ".join)
def unknown_source_update_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def run_pin_moving_command(
    *,
    pin_moving_arguments: list[str],
    locked_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[[], subprocess.CompletedProcess[str]]:
    """Run a command that moves the pin, in a consumer locked to the current head."""

    def run() -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "packs", *pin_moving_arguments, working_directory=locked_consumer
        )

    return run


@pytest.fixture
def pin_manifest(
    *,
    locked_consumer: Path,
    lock_text: str,
    source_work: Path,
    publish_manifest: Callable[[str], str],
) -> Callable[[str], str]:
    """Publish `manifest` and lock its commit unchecked, as an older release could."""

    def pin(manifest: str) -> str:
        locked = read_head_commit(source_work)
        commit = publish_manifest(manifest)
        (locked_consumer / "rulepack.lock").write_text(
            lock_text.replace(locked, commit), encoding="utf-8"
        )
        return commit

    return pin


@pytest.fixture
def unbuildable_pin(
    pin_manifest: Callable[[str], str], unbuildable_pack: UnbuildablePack
) -> str:
    return pin_manifest(unbuildable_pack.manifest)


@pytest.fixture(params=["update", "upgrade"])
def pack_change_command(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[["add", "team/python-core"], ["lock"], ["update"]], ids=" ".join
)
def lock_command(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def _write_empty_lock(lock_file: Path) -> None:
    lock_file.write_text("[sources]\n", encoding="utf-8")


@pytest.fixture
def read_text_spy() -> MagicMock:
    return create_autospec(Path.read_text, side_effect=Path.read_text)


@pytest.fixture
def _install_read_text_spy(
    read_text_spy: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "read_text", read_text_spy)


@pytest.fixture(
    params=[["other/python-core"], ["team/python-core", "other/python-core"]],
    ids=["existing", "together"],
)
def colliding_references(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[".rulepack.toml", "rulepack.lock", "packs.toml"])
def toml_input(
    *, request: pytest.FixtureRequest, path_consumer: Path, source_work: Path
) -> Path:
    root = source_work if request.param == "packs.toml" else path_consumer
    return root / request.param


@pytest.fixture
def toml_field(toml_input: Path) -> str:
    """A top-level field of `toml_input` that must not be an integer."""
    return {
        ".rulepack.toml": "checks_dir",
        "rulepack.lock": "sources",
        "packs.toml": "private",
    }[toml_input.name]


@pytest.fixture
def _lock_aliased_sources(
    *,
    consumer: Path,
    source_url: str,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """Lock `team` and `alias` on main and `topic` on another branch of one URL."""
    run_git(source_work, "push", "--quiet", "origin", "HEAD:refs/heads/topic")
    append_git_sources(
        consumer=consumer, url=source_url, refs={"alias": "main", "topic": "topic"}
    )
    completed = run_rulepack("packs", "lock", working_directory=consumer)
    assert completed.returncode == 0, completed.stderr


@pytest.fixture
def _advance_aliased_branch(
    *,
    source_work: Path,
    _lock_aliased_sources: None,  # pylint: disable=unused-argument  # pins the old head
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, source_work.with_suffix(".git"))


@pytest.fixture
def _trace_git_after_advancing_aliases(
    *,
    monkeypatch: pytest.MonkeyPatch,
    git_trace: Path,
    _advance_aliased_branch: None,  # pylint: disable=unused-argument  # untraced setup
) -> None:
    git_trace.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_TRACE", str(git_trace))
