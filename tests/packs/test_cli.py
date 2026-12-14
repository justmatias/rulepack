import json
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from rulepack.packs.cli import main
from tests import publish_source, read_head_commit, write_source

from .helpers import UnbuildablePack, clear_selection, read_pin


def test_lock_pins_the_branch_head_when_a_git_source_is_declared(
    lock_text: str, source_work: Path
) -> None:
    assert f'commit = "{read_head_commit(source_work)}"' in lock_text
    assert 'ref = "main"' in lock_text


def test_lock_leaves_the_file_unchanged_when_run_twice(
    *,
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


@pytest.mark.usefixtures("_push_new_source_commit")
def test_lock_keeps_the_pin_when_the_branch_moves(
    *,
    locked_consumer: Path,
    lock_text: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (locked_consumer / "rulepack.lock").read_text() == lock_text


@pytest.mark.usefixtures("_push_new_source_commit")
def test_update_moves_the_pin_when_the_branch_has_a_new_commit(
    *,
    locked_consumer: Path,
    scan: Callable[..., tuple[int, dict]],
    lock_text: str,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    assert read_head_commit(source_work) not in lock_text
    completed = run_rulepack("packs", "update", working_directory=locked_consumer)

    assert completed.returncode == 0, completed.stderr
    assert (
        f'commit = "{read_head_commit(source_work)}"'
        in (locked_consumer / "rulepack.lock").read_text()
    )

    exit_code, report = scan(locked_consumer)
    assert exit_code == 1
    assert [finding["rule"] for finding in report["scan"]["findings"]] == [
        "sample-error"
    ]


@pytest.mark.usefixtures("_lock_two_sources")
def test_update_previews_pin_removals_when_sources_leave_the_config(
    *,
    update_case: tuple[list[str], set[str]],
    consumer: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    arguments, expected_removals = update_case
    if "team" in expected_removals:
        (consumer / ".rulepack.toml").write_text("packs = []\n")
    before = read_project_files()
    pins = tomllib.loads(before[1].decode())["sources"]
    assert set(pins) == {"team", "other"}

    preview = run_rulepack(
        "packs", "update", "--dry-run", *arguments, working_directory=consumer
    )
    assert preview.returncode == 0, preview.stderr
    assert read_project_files() == before

    updated = run_rulepack("packs", "update", *arguments, working_directory=consumer)
    assert updated.returncode == 0, updated.stderr
    remaining = tomllib.loads(read_project_files()[1].decode())["sources"]
    removed = pins.keys() - remaining.keys()
    assert removed == expected_removals
    assert [
        line for line in preview.stdout.splitlines() if line.endswith("(removed)")
    ] == [f"{name}: {pins[name]['commit']} -> (removed)" for name in sorted(removed)]


def test_update_previews_selected_rule_changes_when_the_branch_moves(
    *,
    consumer: Path,
    source_work: Path,
    tmp_path: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    pinned = run_rulepack("packs", "lock", working_directory=consumer)
    assert pinned.returncode == 0, pinned.stderr
    previous = read_head_commit(source_work)
    before = read_project_files()

    write_source(
        root=source_work,
        packs={"python-core": ["sample-error", "sample-warning"], "unselected": []},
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
    ]
    assert read_project_files() == before


def test_pack_commands_save_nothing_when_the_new_commit_cannot_build_a_selected_pack(
    *,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    unbuildable_pack: UnbuildablePack,
    publish_manifest: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    before = read_project_files()
    publish_manifest(unbuildable_pack.manifest)

    completed = run_pin_moving_command()

    assert completed.returncode == 2
    assert unbuildable_pack.error in completed.stderr
    assert not completed.stdout
    assert read_project_files() == before


def test_update_preview_reports_no_rule_changes_when_the_branch_has_not_moved(
    *,
    locked_consumer: Path,
    source_work: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    locked = read_head_commit(source_work)
    before = read_project_files()

    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"team: {locked} -> {locked}",
        "  team/python-core:",
        "    no rule changes",
    ]
    assert read_project_files() == before


REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


def test_pack_commands_move_the_pin_when_the_locked_commit_cannot_build_a_pack(
    *,
    unbuildable_pin: str,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    pin_moving_arguments: list[str],
    publish_manifest: Callable[[str], str],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    before = read_project_files()
    assert f'commit = "{unbuildable_pin}"'.encode() in before[1]
    repaired = publish_manifest(REPAIRED_MANIFEST)

    completed = run_pin_moving_command()

    assert completed.returncode == 0, completed.stderr
    after = read_project_files()
    is_dry_run = "--dry-run" in pin_moving_arguments
    assert (after == before) is is_dry_run
    expected = unbuildable_pin if is_dry_run else repaired
    assert f'commit = "{expected}"'.encode() in after[1]


@pytest.mark.usefixtures("_push_new_source_commit")
def test_update_preview_fails_when_the_old_pin_cannot_be_fetched(
    *,
    locked_consumer: Path,
    lock_text: str,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    locked = read_pin(locked_consumer)["commit"]
    (locked_consumer / "rulepack.lock").write_text(
        lock_text.replace(locked, "0" * 40), encoding="utf-8"
    )
    before = read_project_files()

    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )

    assert completed.returncode == 2
    assert "0" * 40 in completed.stderr
    assert not completed.stdout
    assert read_project_files() == before


def test_update_preview_reports_no_rule_diff_when_the_pin_misses_a_check(
    *,
    pin_manifest: Callable[[str], str],
    publish_manifest: Callable[[str], str],
    read_project_files: Callable[[], list[bytes]],
    locked_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    broken = pin_manifest(
        '[packs.python-core]\nchecks = ["sample-error", "typo-check"]\n'
    )
    repaired = publish_manifest(REPAIRED_MANIFEST)
    before = read_project_files()

    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"team: {broken} -> {repaired}",
        (
            "  rule diff unavailable: pack 'team/python-core' is missing check "
            "'typo-check'"
        ),
        "  team/python-core:",
        "    checks: sample-error",
    ]
    assert read_project_files() == before


def test_update_preview_fails_when_the_new_commit_has_no_manifest(
    *,
    locked_consumer: Path,
    source_work: Path,
    tmp_path: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    before = read_project_files()
    (source_work / "packs.toml").unlink()
    publish_source(source_work, tmp_path / "source.git")

    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )

    assert completed.returncode == 2
    assert "has no packs.toml" in completed.stderr
    assert read_project_files() == before


def test_update_fails_when_the_named_source_is_not_a_git_source(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack(
        "packs", "update", "other", working_directory=locked_consumer
    )

    assert completed.returncode == 2
    assert "no git source named other" in completed.stderr


def test_update_skips_path_sources_when_no_source_is_named(
    *,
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
    *,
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
    *,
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
    *,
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


@pytest.mark.usefixtures("_push_new_source_commit")
def test_named_update_saves_nothing_when_a_selection_names_an_undeclared_source(
    *,
    named_update_arguments: list[str],
    locked_consumer: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text().replace(
            '"team/python-core"', '"team/python-core", "gone/core"'
        )
    )
    before = read_project_files()

    completed = run_rulepack(
        "packs", "update", *named_update_arguments, working_directory=locked_consumer
    )

    assert completed.returncode == 2
    assert "pack 'gone/core': no source named 'gone'" in completed.stderr
    assert not completed.stdout
    assert read_project_files() == before


def test_list_rejects_the_lock_when_the_commit_is_a_mutable_ref(
    *,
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
    *,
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
    *,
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


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_previewing_pack_changes(
    *,
    pack_change_command: str,
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
) -> None:
    assert main([pack_change_command, "--dry-run"], start=consumer) == 0
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]


@pytest.mark.usefixtures("_write_empty_lock", "_install_read_text_spy")
def test_reads_lock_once_when_locking_sources(
    *,
    lock_command: list[str],
    consumer: Path,
    lock_file: Path,
    read_text_spy: MagicMock,
) -> None:
    assert "[sources.team]" not in lock_file.read_bytes().decode()

    assert main(lock_command, start=consumer) == 0
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]
    assert "[sources.team]" in lock_file.read_bytes().decode()


def test_add_preserves_files_when_packs_share_a_check(
    *,
    colliding_references: list[str],
    locked_consumer: Path,
    source_url: str,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    if "team/python-core" in colliding_references:
        clear_selection(locked_consumer)
    before = read_project_files()

    result = run_rulepack(
        "packs",
        "add",
        *colliding_references,
        "--source",
        f"other={source_url}@main",
        working_directory=locked_consumer,
    )

    assert result.returncode == 2
    assert (
        "check 'sample-error' is in pack 'team/python-core' and in pack 'other/python-core'"
        in result.stderr
    )
    assert read_project_files() == before


def test_pin_change_fails_when_an_overridden_check_disappears(
    *,
    run_pin_moving_command: Callable[[], subprocess.CompletedProcess[str]],
    append_config: Callable[[str], None],
    publish_manifest: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
) -> None:
    append_config('[pack_overrides]\ndisable = ["sample-error"]\n')
    before = read_project_files()
    publish_manifest("[packs.python-core]\nchecks = []\n")

    result = run_pin_moving_command()

    assert result.returncode == 2
    assert "pack_overrides: unknown checks: sample-error" in result.stderr
    assert not result.stdout
    assert read_project_files() == before


def test_remove_preserves_files_when_an_override_needs_the_pack(
    *,
    locked_consumer: Path,
    append_config: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    append_config('[pack_overrides.severity]\nsample-error = "warning"\n')
    before = read_project_files()

    result = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=locked_consumer
    )

    assert result.returncode == 2
    assert "pack_overrides: unknown checks: sample-error" in result.stderr
    assert read_project_files() == before


def test_lock_preserves_files_when_a_new_source_duplicates_a_check(
    *,
    locked_consumer: Path,
    source_url: str,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text().replace(
            '"team/python-core"', '"team/python-core", "other/python-core"'
        )
        + f'\n[sources.other]\ngit = "{source_url}"\nref = "main"\n',
        encoding="utf-8",
    )
    before = read_project_files()

    result = run_rulepack("packs", "lock", working_directory=locked_consumer)

    assert result.returncode == 2
    assert "check 'sample-error' is in pack" in result.stderr
    assert read_project_files() == before


def test_list_succeeds_when_toml_has_non_ascii_utf8(
    *,
    toml_input: Path,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    original = toml_input.read_bytes() if toml_input.exists() else b""
    valid = original + "\n# café\n".encode()
    toml_input.write_bytes(valid)

    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert toml_input.read_bytes() == valid


def test_list_reports_the_file_when_toml_is_not_utf8(
    *,
    toml_input: Path,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    original = toml_input.read_bytes() if toml_input.exists() else b""
    invalid = original + b"\n# caf\xe9\n"
    toml_input.write_bytes(invalid)

    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 2
    assert f"{toml_input}: expected UTF-8 encoded TOML" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert toml_input.read_bytes() == invalid


def test_list_identifies_the_file_when_a_field_has_the_wrong_type(
    *,
    toml_input: Path,
    toml_field: str,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    invalid = f"{toml_field} = 1\n"
    toml_input.write_text(invalid, encoding="utf-8")

    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 2
    assert str(toml_input) in completed.stderr
    assert toml_field in completed.stderr
    assert toml_input.read_text(encoding="utf-8") == invalid


@pytest.mark.usefixtures("_trace_git_after_advancing_aliases")
def test_update_preview_refreshes_once_per_url_when_sources_share_it(
    *,
    consumer: Path,
    git_trace: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    before = read_project_files()

    completed = run_rulepack("packs", "update", "--dry-run", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    assert read_project_files() == before
    assert git_trace.read_text(encoding="utf-8").count("git fetch --quiet --prune") == 1


@pytest.mark.usefixtures("_trace_git_after_advancing_aliases")
def test_update_refreshes_once_per_url_when_sources_share_it(
    *,
    consumer: Path,
    source_work: Path,
    git_trace: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    names = ("team", "alias", "topic")
    old = read_pin(consumer)["commit"]
    new = read_head_commit(source_work)
    assert old != new
    assert [read_pin(consumer, name)["commit"] for name in names] == [old, old, old]

    completed = run_rulepack("packs", "update", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    assert git_trace.read_text(encoding="utf-8").count("git fetch --quiet --prune") == 1
    assert [read_pin(consumer, name)["commit"] for name in names] == [new, new, old]


@pytest.mark.usefixtures("_trace_git_after_advancing_aliases")
def test_lock_skips_the_refresh_when_every_pin_matches_its_ref(
    *,
    consumer: Path,
    git_trace: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    before = read_project_files()

    completed = run_rulepack("packs", "lock", working_directory=consumer)

    assert completed.returncode == 0, completed.stderr
    assert read_project_files() == before
    assert "git fetch --quiet --prune" not in git_trace.read_text(encoding="utf-8")


@pytest.mark.parametrize("bad_pack_name", ["bad/name", ""])
def test_list_identifies_manifest_when_pack_name_is_invalid(
    *,
    bad_pack_name: str,
    source_work: Path,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (source_work / "packs.toml").write_text(
        f'[packs."{bad_pack_name}"]\nchecks = []\n', encoding="utf-8"
    )

    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "packs.toml" in completed.stderr
    assert repr(bad_pack_name) in completed.stderr
    assert "Traceback" not in completed.stderr
