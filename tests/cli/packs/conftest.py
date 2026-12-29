import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest

from rulepack.config import resolve_config
from rulepack.core.ports import SourceVcs
from rulepack.packs import SourceLocker
from tests.cli.helpers import RunCommand
from tests.helpers import publish_source, read_head_commit, run_git, write_source
from tests.packs import UnbuildablePack

from .helpers import (
    add_unlisted_check,
    append_git_sources,
    mark_unlisted_check_private,
    read_pin,
)


@pytest.fixture
def publish_tag(
    *,
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Publish a new source commit under a new or moved tag; return the commit."""

    def publish(tag: str) -> str:
        # Appended, so moving a tag still has a change to commit.
        with (source_work / "notes.md").open("a", encoding="utf-8") as notes:
            notes.write(f"{tag}\n")
        publish_source(source_work, tmp_path / "source.git")
        run_git(source_work, "tag", "--force", tag)
        run_git(source_work, "push", "--quiet", "--force", "origin", tag)
        return read_head_commit(source_work)

    return publish


@pytest.fixture
def set_ref(consumer: Path) -> Callable[[str], None]:
    """Point the consumer's source at a ref without locking it."""

    def replace_ref(ref: str) -> None:
        config = consumer / ".rulepack.toml"
        config.write_text(
            config.read_text(encoding="utf-8").replace(
                'ref = "main"', f'ref = "{ref}"'
            ),
            encoding="utf-8",
        )

    return replace_ref


@pytest.fixture
def lock_at_ref(
    *, consumer: Path, set_ref: Callable[[str], None], run_rulepack: RunCommand
) -> Callable[[str], None]:
    """Point the consumer's source at a ref and lock it."""

    def lock(ref: str) -> None:
        set_ref(ref)
        completed = run_rulepack("packs", "lock", working_directory=consumer)
        assert completed.returncode == 0, completed.stderr

    return lock


@pytest.fixture
def drifted_config_commit(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
) -> str:
    """Lock team at v2.0.0, then restore its config ref to v1.0.0; return the commit."""
    publish_tag("v1.0.0")
    locked = publish_tag("v2.0.0")
    lock_at_ref("v2.0.0")
    assert read_pin(consumer)["commit"] == locked
    config_file = consumer / ".rulepack.toml"
    config_file.write_text(
        config_file.read_text(encoding="utf-8").replace(
            'ref = "v2.0.0"', 'ref = "v1.0.0"'
        ),
        encoding="utf-8",
    )
    return locked


@pytest.fixture
def upgrade(consumer: Path, run_rulepack: RunCommand) -> RunCommand:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack("packs", "upgrade", *arguments, working_directory=consumer)

    return run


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
def lint_source_packs(
    run_rulepack: RunCommand, source_work: Path
) -> Callable[[], tuple[int, dict[str, Any]]]:
    def run() -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "packs", "validate", "--json", working_directory=source_work
        )
        assert "Traceback" not in completed.stderr
        return completed.returncode, json.loads(completed.stdout)["packs"]

    return run


@pytest.fixture
def _list_missing_check(source_work: Path) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "core": []})
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "checks = []", 'checks = ["typo-check"]'
        ),
        encoding="utf-8",
    )


@pytest.fixture
def _rename_check_file(source_work: Path) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.rename(check.with_name("different.yaml"))


@pytest.fixture
def _add_unlisted_check(source_work: Path) -> None:
    add_unlisted_check(source_work)


@pytest.fixture
def _mark_unlisted_check_private(source_work: Path) -> None:
    mark_unlisted_check_private(source_work)


@pytest.fixture
def _export_check_without_tests(source_work: Path) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-error", "sample-warning"]}
    )
    (source_work / "lint" / "rule-tests" / "sample-warning-test.yml").unlink()


@pytest.fixture(
    params=[
        None,
        "_rename_check_file",
        "_split_examples_across_nested_files",
        "_mark_unlisted_check_private",
    ],
    ids=["all-listed", "renamed-file", "split-examples", "private-without-tests"],
)
def _keep_source_valid(request: pytest.FixtureRequest) -> None:
    """Change the source's layout in a way validation must accept."""
    if request.param:
        request.getfixturevalue(request.param)


@pytest.fixture(
    params=["", "invalid:\n", "invalid: []\n"], ids=["missing", "null", "empty"]
)
def _remove_invalid_examples(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(
        test.read_text(encoding="utf-8").partition("invalid:")[0] + request.param,
        encoding="utf-8",
    )


@pytest.fixture
def _split_examples_across_nested_files(source_work: Path) -> None:
    """sample-error's valid case in one file, its invalid case in another's second document."""
    mark_unlisted_check_private(source_work)
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid:\n  - 'x = 1'\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: sample-warning\nvalid:\n  - 'x = 1'\n---\n"
        "id: sample-error\ninvalid:\n"
        "  - |\n    try:\n        run()\n    except:\n        pass\n",
        encoding="utf-8",
    )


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


@pytest.fixture(params=[["upgrade"], ["upgrade", "--dry-run"]], ids=" ".join)
def pin_moving_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def run_pin_moving_command(
    *, pin_moving_arguments: list[str], locked_consumer: Path, run_rulepack: RunCommand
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
        ".rulepack.toml": "packs",
        "rulepack.lock": "sources",
        "packs.toml": "private",
    }[toml_input.name]


@pytest.fixture
def _lock_aliased_sources(
    *, consumer: Path, source_url: str, source_work: Path, run_rulepack: RunCommand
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
    _lock_aliased_sources: None,
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, source_work.with_suffix(".git"))


@pytest.fixture
def _trace_git_after_advancing_aliases(
    *,
    monkeypatch: pytest.MonkeyPatch,
    git_trace: Path,
    _advance_aliased_branch: None,
) -> None:
    git_trace.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_TRACE", str(git_trace))


@pytest.fixture
def credential_consumer(
    *,
    consumer: Path,
    source_url: str,
    monkeypatch: pytest.MonkeyPatch,
    source_vcs: SourceVcs,
) -> Path:
    """A consumer locked to a URL with credentials, which git reads locally."""
    url = "https://user:TOKEN@example.invalid/repo.git"
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{source_url}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", url)
    config = consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(source_url, url), encoding="utf-8"
    )
    SourceLocker(config=resolve_config(start=consumer), sources=source_vcs).lock()
    return consumer
