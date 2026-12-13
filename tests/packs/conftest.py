import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Self
from unittest.mock import MagicMock, create_autospec

import pytest

from rulepack.utils import Settings
from tests import (
    publish_source,
    read_head_commit,
    run_git,
    write_source,
)

from .helpers import UnbuildablePack, append_git_sources, clear_selection, read_pin


@pytest.fixture
def publish_tag(
    *,
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Publish a new source commit under a tag; return the commit."""

    def publish(tag: str) -> str:
        (source_work / "notes.md").write_text(f"{tag}\n", encoding="utf-8")
        publish_source(source_work, tmp_path / "source.git")
        run_git(source_work, "tag", tag)
        run_git(source_work, "push", "--quiet", "origin", tag)
        return read_head_commit(source_work)

    return publish


@pytest.fixture(params=["v2.0.0", "v2.0.0-rc.1"])
def newest_ref(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def lock_at_ref(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[[str], None]:
    """Point the consumer's source at a ref and lock it."""

    def lock(ref: str) -> None:
        config = consumer / ".rulepack.toml"
        config.write_text(
            config.read_text(encoding="utf-8").replace(
                'ref = "main"', f'ref = "{ref}"'
            ),
            encoding="utf-8",
        )
        completed = run_rulepack("packs", "lock", working_directory=consumer)
        assert completed.returncode == 0, completed.stderr

    return lock


@pytest.fixture(params=[None, '[packs.other]\nchecks = ["sample-error"]\n'])
def old_manifest(request: pytest.FixtureRequest) -> str | None:
    return request.param


@pytest.fixture
def publish_old_pin(
    *,
    consumer: Path,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
) -> Callable[[str | None], str]:
    def publish(manifest: str | None) -> str:
        clear_selection(consumer)
        if manifest is None:
            (source_work / "packs.toml").unlink()
        else:
            write_source(root=source_work, packs={}, manifest=manifest)
        old = publish_tag("v1.0.0")
        lock_at_ref("v1.0.0")
        config = consumer / ".rulepack.toml"
        config.write_text(
            config.read_text().replace("packs = []", 'packs = ["team/python-core"]')
        )
        write_source(root=source_work, packs={"python-core": ["sample-error"]})
        return old

    return publish


@pytest.fixture(
    params=[([], {"other"}), ([], {"team", "other"}), (["team"], set())],
    ids=["remove-one", "remove-all", "named-update"],
)
def update_case(request: pytest.FixtureRequest) -> tuple[list[str], set[str]]:
    return request.param


@pytest.fixture(
    params=[
        ("team/core", "other/extra", "# keep string"),
        ("other/extra", {"source": "team", "name": "core"}, "# inline"),
    ],
)
def mixed_pack_removal(
    request: pytest.FixtureRequest,
) -> tuple[str, str | dict[str, str], str]:
    return request.param


@pytest.fixture
def lock_selection(
    *,
    consumer: Path,
    source_url: str,
    lock_file: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[[str], dict[str, dict[str, str]]]:
    def lock(packs: str) -> dict[str, dict[str, str]]:
        (consumer / ".rulepack.toml").write_text(packs, encoding="utf-8")
        append_git_sources(
            consumer=consumer, url=source_url, refs={"team": "main", "other": "main"}
        )
        locked = run_rulepack("packs", "lock", working_directory=consumer)
        assert locked.returncode == 0, locked.stderr
        pins: dict[str, dict[str, str]] = tomllib.loads(
            lock_file.read_text(encoding="utf-8")
        )["sources"]
        assert pins.keys() == {"team", "other"}
        return pins

    return lock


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
def read_project_files(consumer: Path) -> Callable[[], list[bytes]]:
    def read() -> list[bytes]:
        return [
            (consumer / name).read_bytes()
            for name in (".rulepack.toml", "rulepack.lock")
        ]

    return read


@pytest.fixture
def upgrade(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack("packs", "upgrade", *arguments, working_directory=consumer)

    return run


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
    """Force-push main to a new root commit, so no ref points at the locked one.

    The cache's partial clone still gets the locked commit: git fetches a missing
    object from the server by its id.
    """
    run_git(source_work, "checkout", "--quiet", "--orphan", "rewritten")
    run_git(source_work, "commit", "--quiet", "-m", "rewritten")
    run_git(source_work, "push", "--quiet", "--force", "origin", "rewritten:main")
    # Otherwise a clone gets the old pack whole, unreachable commit included.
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


@pytest.fixture
def _patch_rename_to_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(_pending: Path, _destination: Path) -> Path:
        raise PermissionError("rename denied")

    monkeypatch.setattr(Path, "replace", deny)


BROKEN_LISTED_PACKS = [
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "typo-check"]\n',
            error="pack 'team/python-core' is missing check 'typo-check'",
        ),
        id="missing-check",
    ),
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "sample-error"]\n',
            error="pack 'team/python-core' lists check 'sample-error' twice",
        ),
        id="repeated-check",
    ),
]


@pytest.fixture(
    params=[
        pytest.param(
            UnbuildablePack(
                manifest='[packs.renamed]\nchecks = ["sample-error"]\n',
                error="source 'team' has no pack 'python-core'",
            ),
            id="missing-pack",
        ),
        *BROKEN_LISTED_PACKS,
    ]
)
def unbuildable_pack(request: pytest.FixtureRequest) -> UnbuildablePack:
    return request.param


@pytest.fixture(params=BROKEN_LISTED_PACKS)
def broken_listed_pack(request: pytest.FixtureRequest) -> UnbuildablePack:
    """A pack the manifest lists but the source cannot build."""
    return request.param


@pytest.fixture
def add_team_pack(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[[], subprocess.CompletedProcess[str]]:
    """Run `packs add team/python-core` from the published source in a fresh repo."""

    def run() -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "packs",
            "add",
            "team/python-core",
            "--source",
            f"team={source_url}@main",
            working_directory=fresh_repository,
        )

    return run


@pytest.fixture
def publish_manifest(
    *,
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Push a source commit whose packs.toml is `manifest`; return the commit."""

    def publish(manifest: str) -> str:
        write_source(root=source_work, packs={}, manifest=manifest)
        publish_source(source_work, tmp_path / "source.git")
        return read_head_commit(source_work)

    return publish


@pytest.fixture(
    params=[["update"], ["update", "--dry-run"], ["upgrade"], ["upgrade", "--dry-run"]],
    ids=" ".join,
)
def pin_moving_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[["team"], ["--dry-run", "team"]], ids=" ".join)
def named_update_arguments(request: pytest.FixtureRequest) -> list[str]:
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
def lock_file(consumer: Path) -> Path:
    return consumer / "rulepack.lock"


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


@pytest.fixture
def git_trace(tmp_path: Path) -> Path:
    return tmp_path / "git.trace"


@pytest.fixture
def _trace_git(monkeypatch: pytest.MonkeyPatch, git_trace: Path) -> None:
    monkeypatch.setenv("GIT_TRACE", str(git_trace))


@pytest.fixture
def _lock_shared_sources(
    *,
    consumer: Path,
    source_url: str,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
) -> None:
    old = publish_tag("v1.0.0")
    append_git_sources(
        consumer=consumer,
        url=source_url,
        refs={"release": "v1.0.0", "untouched": "v1.0.0"},
    )
    lock_at_ref("main")
    assert read_pin(consumer)["commit"] == old
    assert read_pin(consumer, "release")["commit"] == old
    run_git(source_work, "push", "origin", f"{old}:refs/heads/v2.0.0")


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
def _change_to_source_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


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


@pytest.fixture
def _set_git_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_GIT_TIMEOUT", "12.5")


class _FakeStalledPopen:
    def __init__(self, command: list[str], timeouts: list[float | None]) -> None:
        self.args = command
        self.pid = -1
        self.returncode = 0
        self.stdout = None
        self.stderr = None
        self.killed = False
        self._timeouts = timeouts

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        self._timeouts.append(timeout)
        if self.killed:
            return b"", b""
        raise subprocess.TimeoutExpired(self.args, timeout or 0.0)

    def kill(self) -> None:
        self.killed = True

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return -9 if self.killed else 0


@pytest.fixture
def install_stalled_git(monkeypatch: pytest.MonkeyPatch) -> Callable[[], list[float | None]]:
    """Replace `git` Popen with a synchronous fake that checks the timeout."""

    def install() -> list[float | None]:
        timeouts: list[float | None] = []
        real_popen = subprocess.Popen

        def popen_with_fake(
            command: list[str], **kwargs: object
        ) -> subprocess.Popen[bytes] | _FakeStalledPopen:
            if command[:1] == ["git"]:
                return _FakeStalledPopen(command, timeouts)
            return real_popen(command, **kwargs)  # type: ignore[call-overload]

        monkeypatch.setattr(subprocess, "Popen", popen_with_fake)
        monkeypatch.setattr(Settings, "RULEPACK_GIT_TIMEOUT", 0.05)
        return timeouts

    return install
