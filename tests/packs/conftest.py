import subprocess
import tomllib
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.pytest_plugin import register_fixture

from rulepack.packs import LockEntry, Pack
from rulepack.utils import Settings
from tests import publish_source, read_head_commit, run_git, write_source
from tests.conftest import BROKEN_LISTED_PACKS

from .helpers import UnbuildablePack, append_git_sources, clear_selection, read_pin


@register_fixture
class LockEntryFactory(ModelFactory[LockEntry]):
    ref = "main"


@register_fixture
class PackFactory(ModelFactory[Pack]):
    pass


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
def upgrade(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack("packs", "upgrade", *arguments, working_directory=consumer)

    return run


@pytest.fixture
def _patch_rename_to_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(_pending: Path, _destination: Path) -> Path:
        raise PermissionError("rename denied")

    monkeypatch.setattr(Path, "replace", deny)


@pytest.fixture
def block_rename() -> Callable[[str], AbstractContextManager[None]]:
    """Fail renames onto files with the given name, so that write never lands."""
    replace = Path.replace

    @contextmanager
    def block(name: str) -> Generator[None, None, None]:
        def deny(pending: Path, destination: Path) -> Path:
            if Path(destination).name == name:
                raise PermissionError("rename denied")
            return replace(pending, destination)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Path, "replace", deny)
            yield

    return block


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
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run `packs add team/python-core` from the published source in a repository."""

    def run(
        repository: Path = fresh_repository,
    ) -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "packs",
            "add",
            "team/python-core",
            "--source",
            f"team={source_url}@main",
            working_directory=repository,
        )

    return run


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


@pytest.fixture
def _lock_distinct_sources(
    *,
    consumer: Path,
    source_work: Path,
    source_url: str,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
) -> None:
    other_work = source_work.parent / "other-work"
    other_bare = source_work.parent / "other.git"
    write_source(root=other_work, packs={"python-core": ["sample-error"]})
    publish_source(other_work, other_bare)
    run_git(other_work, "tag", "v1.0.0")
    run_git(other_work, "push", "--quiet", "origin", "v1.0.0")
    other_v1 = read_head_commit(other_work)
    other_url = other_bare.resolve().as_uri()

    team_v1 = publish_tag("v1.0.0")
    run_git(source_work, "push", "origin", f"{team_v1}:refs/heads/v1.0.0")
    append_git_sources(
        consumer=consumer,
        url=source_url,
        refs={"team_alias": "v1.0.0"},
    )
    append_git_sources(
        consumer=consumer,
        url=other_url,
        refs={"other": "v1.0.0", "other_alias": "v1.0.0"},
    )
    lock_at_ref("v1.0.0")
    assert read_pin(consumer, "team")["commit"] == team_v1
    assert read_pin(consumer, "other")["commit"] == other_v1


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
def _set_git_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_GIT_TIMEOUT", "12.5")


@pytest.fixture
def install_stalled_git(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[], list[float]]:
    """Replace timed `git` calls with a synchronous fake that raises TimeoutExpired."""

    def install() -> list[float]:
        timeouts: list[float] = []
        real_run = subprocess.run

        def run_with_fake(
            command: list[str], *args: object, **kwargs: object
        ) -> subprocess.CompletedProcess[bytes]:
            timeout = kwargs.get("timeout")
            if command[:1] == ["git"] and isinstance(timeout, float):
                timeouts.append(timeout)
                raise subprocess.TimeoutExpired(command, timeout)
            return real_run(  # pylint: disable=subprocess-run-check  # caller passes check
                command,
                *args,
                **kwargs,  # type: ignore[call-overload]
            )

        monkeypatch.setattr(subprocess, "run", run_with_fake)
        monkeypatch.setattr(Settings, "RULEPACK_GIT_TIMEOUT", 0.05)
        return timeouts

    return install
