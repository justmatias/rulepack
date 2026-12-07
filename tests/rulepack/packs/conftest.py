import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.rulepack.helpers import init_git_repository, run_git

from .helpers import (
    SAMPLE_CHECKS,
    publish_source,
    read_head_commit,
    write_consumer,
    write_source,
)


@pytest.fixture(autouse=True)
def _isolate_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture
def cache_directory(tmp_path: Path) -> Path:
    return tmp_path / "cache" / "rulepack" / "sources"


@pytest.fixture
def source_work(tmp_path: Path) -> Path:
    work = tmp_path / "source"
    write_source(work, {"python-core": ["sample-error"]})
    return work


@pytest.fixture
def source_url(tmp_path: Path, source_work: Path) -> str:
    return publish_source(source_work, tmp_path / "source.git")


@pytest.fixture
def fresh_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "fresh"
    repository.mkdir()
    return init_git_repository(repository)


@pytest.fixture
def consumer(tmp_path: Path, source_url: str) -> Path:
    """A git repo with a bare except, selecting team/python-core from a git source."""
    repository = tmp_path / "consumer"
    write_consumer(repository, f'git = "{source_url}"\nref = "main"\n')
    return init_git_repository(repository)


@pytest.fixture
def locked_consumer(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Path:
    completed = run_rulepack("packs", "lock", working_directory=consumer)
    assert completed.returncode == 0, completed.stderr
    return consumer


@pytest.fixture
def publish_tag(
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
    lock_text: str,  # pylint: disable=unused-argument  # lock populates the cache first
    cache_directory: Path,
    tmp_path: Path,
) -> None:
    cache_directory.rename(tmp_path / "evicted-cache")


@pytest.fixture
def lock_text(locked_consumer: Path) -> str:
    return (locked_consumer / "rulepack.lock").read_text(encoding="utf-8")


@pytest.fixture
def _push_new_source_commit(
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, tmp_path / "source.git")


@pytest.fixture
def path_consumer(tmp_path: Path, source_work: Path) -> Path:
    """A folder, not a git repo, selecting team/python-core from a path source."""
    repository = tmp_path / "local"
    write_consumer(repository, f'path = "{source_work.as_posix()}"\n')
    return repository


@pytest.fixture
def _rewrite_source_history(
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
def scan(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[..., tuple[int, dict]]:
    def run(repository: Path, *arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--only", "scan", "--json", *arguments, working_directory=repository
        )
        return completed.returncode, json.loads(completed.stdout or "{}")

    return run


@pytest.fixture(params=["added.py", "before\u2028after.py"])
def staged_filename(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def append_config(locked_consumer: Path) -> Callable[[str], None]:
    def append(text: str) -> None:
        config = locked_consumer / ".rulepack.toml"
        config.write_text(config.read_text(encoding="utf-8") + text, encoding="utf-8")

    return append


@pytest.fixture
def _write_local_check_with_pack_id(locked_consumer: Path) -> None:
    """The repo's own sample-error, which never matches."""
    checks = locked_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (checks / "rules" / "local.yml").write_text(
        "id: sample-error\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


@pytest.fixture(
    params=[
        lambda text: text.replace("id: sample-error\n", ""),
        lambda text: text + "---\n{}\n",
    ],
    ids=["missing-id", "empty-rule"],
)
def _write_pack_rule_without_id(
    request: pytest.FixtureRequest, source_work: Path
) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(request.param(check.read_text()), encoding="utf-8")


@pytest.fixture
def _break_pack_rule_tests(source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text("id: [unclosed\n", encoding="utf-8")


@pytest.fixture
def _write_pack_rule_test_as_a_list(source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text("- id: sample-error\n", encoding="utf-8")


@pytest.fixture(params=["on", "0123", "false"])
def plain_scalar_check_id(request: pytest.FixtureRequest, source_work: Path) -> str:
    check_id = request.param
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(
        check.read_text(encoding="utf-8").replace(
            "id: sample-error", f"id: {check_id}"
        ),
        encoding="utf-8",
    )
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("sample-error", check_id),
        encoding="utf-8",
    )
    return check_id


@pytest.fixture
def lint_source_packs(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], source_work: Path
) -> Callable[[], tuple[int, dict]]:
    def run() -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--only", "packs", "--json", working_directory=source_work
        )
        return completed.returncode, json.loads(completed.stdout)["packs"]

    return run


@pytest.fixture
def _list_missing_check(source_work: Path) -> None:
    write_source(source_work, {"python-core": ["sample-error"], "core": []})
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
def _move_source_checks_to_custom_folder(source_work: Path) -> None:
    (source_work / "lint").rename(source_work / "custom")
    (source_work / ".rulepack.toml").write_text(
        'checks_dir = "custom"\n', encoding="utf-8"
    )


@pytest.fixture
def _link_source_sgconfig_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside.yml"
    outside.write_text("ruleDirs: [rules]", encoding="utf-8")
    try:
        (source_work / "lint" / "sgconfig.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def _add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )


@pytest.fixture
def _mark_unlisted_check_private(
    _add_unlisted_check: None,  # pylint: disable=unused-argument  # the check exists first
    source_work: Path,
) -> None:
    write_source(
        source_work, {"python-core": ["sample-error"]}, 'private = ["sample-warning"]\n'
    )


@pytest.fixture
def _remove_manifest(source_work: Path) -> None:
    (source_work / "packs.toml").unlink()


@pytest.fixture(
    params=[
        ("packs.toml", "[packs\n", "packs.toml"),
        (".rulepack.toml", "checks_dir = 1\n", "invalid checks_dir path"),
        ("lint/sgconfig.yml", "ruleDirs: 1\n", "sgconfig.yml"),
    ],
    ids=["manifest", "checks-dir", "sgconfig"],
)
def broken_source_message(request: pytest.FixtureRequest, source_work: Path) -> str:
    """Break one source file; return the text its error must contain."""
    name, content, message = request.param
    (source_work / name).write_text(content, encoding="utf-8")
    return message


@pytest.fixture(
    params=[
        ("python-core", "select packs as '<source>/<pack>'"),
        ("missing/python-core", "no source named 'missing'"),
    ],
    ids=["no-source", "unknown-source"],
)
def invalid_pack_message(request: pytest.FixtureRequest, path_consumer: Path) -> str:
    """Select a pack that cannot exist; return the text its error must contain."""
    name, message = request.param
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", name),
        encoding="utf-8",
    )
    return message


@pytest.fixture
def _write_tag_object_to_lock(
    locked_consumer: Path, lock_text: str, source_work: Path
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


@pytest.fixture
def _require_examples(source_work: Path) -> None:
    (source_work / ".rulepack.toml").write_text(
        "[source_lint]\nrequire_examples = true\n", encoding="utf-8"
    )


@pytest.fixture
def _export_check_without_tests(source_work: Path) -> None:
    write_source(source_work, {"python-core": ["sample-error", "sample-warning"]})
    (source_work / "lint" / "rule-tests" / "sample-warning-test.yml").unlink()


@pytest.fixture(params=["", "invalid: true\n"], ids=["missing", "not-a-list"])
def _remove_invalid_examples(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(
        test.read_text(encoding="utf-8").partition("invalid:")[0] + request.param,
        encoding="utf-8",
    )


@pytest.fixture
def _split_examples_across_nested_files(source_work: Path) -> None:
    """sample-error's valid case in one file, its invalid case in another's second document."""
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid: ['x = 1']\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: private-check\nvalid: ['x = 1']\n---\n"
        "id: sample-error\ninvalid: ['try: run()\nexcept: pass']\n",
        encoding="utf-8",
    )


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    try:
        (source_work / "lint" / "rule-tests" / "linked.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")
