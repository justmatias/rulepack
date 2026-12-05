import json
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.packs import fetch

from .helpers import publish_source, read_head_commit, write_source


def test_lock_pins_the_branch_head_when_a_git_source_is_declared(
    lock_text: str, source_work: Path
) -> None:
    assert f'commit = "{read_head_commit(source_work)}"' in lock_text
    assert 'ref = "main"' in lock_text


def test_lock_leaves_the_file_unchanged_when_run_twice(
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


@pytest.mark.usefixtures("_push_new_source_commit")
def test_lock_keeps_the_pin_when_the_branch_moves(
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


@pytest.mark.usefixtures("_push_new_source_commit")
def test_update_moves_the_pin_when_the_branch_has_a_new_commit(
    locked_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "update", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (
        f'commit = "{read_head_commit(source_work)}"'
        in (locked_consumer / "rulepack.lock").read_text()
    )


def test_update_previews_selected_rule_changes_when_the_branch_moves(
    consumer: Path,
    source_work: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_source(
        source_work,
        {"python-core": ["sample-error"], "retired": ["sample-warning"]},
    )
    publish_source(source_work, tmp_path / "source.git")
    config = consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            '"team/python-core"', '"team/python-core", "team/retired"'
        ),
        encoding="utf-8",
    )
    pinned = run_rulepack("packs", "lock", working_directory=consumer)
    assert pinned.returncode == 0, pinned.stderr
    previous = read_head_commit(source_work)
    project_files = (config, consumer / "rulepack.lock")
    before = [path.read_bytes() for path in project_files]

    write_source(
        source_work,
        {"python-core": ["sample-error", "sample-warning"], "unselected": []},
    )
    rule = source_work / "lint" / "rules" / "sample-error.yml"
    rule.write_text(
        rule.read_text(encoding="utf-8").replace(
            "severity: error", "severity: warning"
        ),
        encoding="utf-8",
    )
    publish_source(source_work, tmp_path / "source.git")

    completed = run_rulepack(
        "packs", "update", "--dry-run", "team", working_directory=consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"team: {previous} -> {read_head_commit(source_work)}",
        "  team/python-core:",
        "    added: sample-warning",
        "    changed: sample-error",
        "  team/retired: missing from proposed commit",
        "    removed: sample-warning",
    ]
    assert [path.read_bytes() for path in project_files] == before


def test_update_reports_the_selected_pack_missing_when_the_manifest_is_deleted(
    locked_consumer: Path,
    source_work: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    previous = read_head_commit(source_work)
    (source_work / "packs.toml").unlink()
    publish_source(source_work, tmp_path / "source.git")

    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"team: {previous} -> {read_head_commit(source_work)}",
        "  team/python-core: missing from proposed commit",
        "    removed: sample-error",
    ]


def test_update_fails_when_the_named_source_is_not_a_git_source(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack(
        "packs", "update", "other", working_directory=locked_consumer
    )

    assert completed.returncode == 2
    assert "no git source named other" in completed.stderr


def test_update_skips_path_sources_when_no_source_is_named(
    locked_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text() + f'\n[sources.local]\npath = "{source_work.as_posix()}"\n'
    )

    completed = run_rulepack("packs", "update", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert "[sources.local]" not in (locked_consumer / "rulepack.lock").read_text()


def test_list_reports_packs_and_the_locked_commit_when_asked_for_json(
    locked_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack(
        "packs", "list", "--json", working_directory=locked_consumer
    )

    team = json.loads(completed.stdout)["team"]
    assert team["commit"] == read_head_commit(source_work)
    assert team["packs"] == {"python-core": ["sample-error"]}


def test_list_fails_with_the_lock_message_when_the_source_is_not_locked(
    consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("packs", "list", working_directory=consumer)

    assert completed.returncode == 2
    assert "run `rulepack packs lock`" in completed.stderr


def test_list_fails_with_the_lock_message_when_the_ref_changed_since_locking(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(config.read_text().replace('ref = "main"', 'ref = "v2"'))

    completed = run_rulepack("packs", "list", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "changed since it was locked" in completed.stderr
    assert "run `rulepack packs lock`" in completed.stderr


@pytest.mark.usefixtures("_evict_cached_source")
def test_list_fetches_the_locked_commit_when_the_cache_is_cold(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:

    completed = run_rulepack(
        "packs", "list", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert "python-core" in json.loads(completed.stdout)["team"]["packs"]


def test_list_reads_a_path_source_when_it_has_no_lock_entry(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("packs", "list", "--json", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["team"]["commit"] is None
    assert not (path_consumer / "rulepack.lock").exists()


def test_lint_rejects_the_rule_directory_when_it_escapes_the_source(
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (source_work / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../../outside]\n", encoding="utf-8"
    )

    completed = run_rulepack("lint", "--only", "scan", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "ruleDir escapes the source" in completed.stderr


@pytest.mark.usefixtures("_link_source_sgconfig_outside")
def test_lint_rejects_the_source_sgconfig_when_it_links_outside_the_source(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("lint", "--only", "scan", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "sgconfig escapes the source" in completed.stderr


def test_fetch_clone_keeps_the_other_clone_when_a_parallel_run_finished_first(
    source_url: str, source_work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replace = Path.replace

    def publish_after_another_clone(pending: Path, destination: Path) -> Path:
        winner = pending.with_name("winner")
        shutil.copytree(pending, winner)
        (winner / "winner-marker").touch()
        replace(winner, destination)
        return replace(pending, destination)

    monkeypatch.setattr(Path, "replace", publish_after_another_clone)

    clone = fetch.fetch_clone(source_url)

    assert read_head_commit(clone) == read_head_commit(source_work)
    assert (clone / "winner-marker").is_file()
    assert list(clone.parent.iterdir()) == [clone]


def test_lock_writes_lf_line_endings_when_run_on_any_platform(
    locked_consumer: Path,
) -> None:
    assert b"\r" not in (locked_consumer / "rulepack.lock").read_bytes()


@pytest.mark.usefixtures("_rewrite_source_history", "_evict_cached_source")
def test_list_fetches_the_locked_commit_when_no_ref_points_at_it(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    locked = tomllib.loads((locked_consumer / "rulepack.lock").read_text())

    completed = run_rulepack(
        "packs", "list", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    team = json.loads(completed.stdout)["team"]
    assert team["commit"] == locked["sources"]["team"]["commit"]
    assert "python-core" in team["packs"]


def test_list_reports_no_commit_when_a_locked_source_became_a_path(
    locked_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (locked_consumer / ".rulepack.toml").write_text(
        f'[sources.team]\npath = "{source_work.as_posix()}"\n'
    )

    completed = run_rulepack(
        "packs", "list", "--json", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["team"]["commit"] is None


def test_update_ignores_unselected_sources_when_given_a_name(
    locked_consumer: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write(f'\n[sources.other]\ngit = "{source_url}"\nref = "missing-ref"\n')

    completed = run_rulepack(
        "packs", "update", "team", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr


def test_list_rejects_the_lock_when_the_commit_is_a_mutable_ref(
    locked_consumer: Path,
    lock_text: str,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (locked_consumer / "rulepack.lock").write_text(
        lock_text.replace(read_head_commit(source_work), "main"), encoding="utf-8"
    )

    completed = run_rulepack("packs", "list", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "sources.team.commit" in completed.stderr


def test_lock_cleans_staging_when_clone_fails(
    consumer: Path,
    cache_directory: Path,
    tmp_path: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    missing = (tmp_path / "missing.git").as_uri()
    (consumer / ".rulepack.toml").write_text(
        f'[sources.team]\ngit = "{missing}"\nref = "main"\n', encoding="utf-8"
    )

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 2
    assert not list(cache_directory.glob("*/clone-*"))


def test_list_prints_packs_and_checks_when_json_is_not_set(
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"team: {source_work}",
        "  team/python-core: sample-error",
    ]


def test_update_preview_reports_no_sources_when_none_is_a_git_source(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "No git sources to update.\n"


@pytest.mark.usefixtures("_write_tag_object_to_lock")
def test_list_rejects_the_lock_when_the_pin_is_a_tag_object(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("packs", "list", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "does not name its own commit" in completed.stderr


@pytest.mark.usefixtures("_patch_rename_to_fail")
def test_fetch_clone_leaves_nothing_behind_when_the_rename_fails(
    source_url: str, cache_directory: Path
) -> None:
    with pytest.raises(PermissionError, match="rename denied"):
        fetch.fetch_clone(source_url)

    assert not list(cache_directory.glob("*/*"))
