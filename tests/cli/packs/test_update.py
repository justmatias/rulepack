import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import publish_source, read_head_commit, write_source
from tests.packs.helpers import UnbuildablePack, read_pin

REPAIRED_MANIFEST = '[packs.python-core]\nchecks = ["sample-error"]\n'


@pytest.mark.usefixtures("_push_new_source_commit")
def test_update_moves_the_pin_when_the_branch_has_a_new_commit(
    *,
    locked_consumer: Path,
    scan: Callable[..., tuple[int, dict[str, Any]]],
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


def test_update_preview_reports_no_sources_when_none_is_a_git_source(
    path_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack(
        "packs", "update", "--dry-run", working_directory=path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "No git sources to update.\n"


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


def test_update_preview_and_apply_agree_on_stale_pins_when_scope_changes(
    *,
    locked_consumer: Path,
    read_project_files: Callable[[], list[bytes]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_file = locked_consumer / "rulepack.lock"
    stale_pin = (
        '\n[sources.stale]\ngit = "https://example.invalid/stale.git"\n'
        'ref = "main"\ncommit = "' + "0" * 40 + '"\n'
    )
    lock_file.write_text(
        lock_file.read_text(encoding="utf-8") + stale_pin, encoding="utf-8"
    )
    before = read_project_files()

    named_preview = run_rulepack(
        "packs", "update", "--dry-run", "team", working_directory=locked_consumer
    )
    assert named_preview.returncode == 0, named_preview.stderr
    assert "(removed)" not in named_preview.stdout
    assert read_project_files() == before

    named_apply = run_rulepack(
        "packs", "update", "team", working_directory=locked_consumer
    )
    assert named_apply.returncode == 0, named_apply.stderr
    assert "[sources.stale]" in lock_file.read_text(encoding="utf-8")

    all_preview = run_rulepack(
        "packs", "update", "--dry-run", working_directory=locked_consumer
    )
    assert all_preview.returncode == 0, all_preview.stderr
    assert "stale:" in all_preview.stdout and "(removed)" in all_preview.stdout
    assert "[sources.stale]" in lock_file.read_text(encoding="utf-8")

    all_apply = run_rulepack("packs", "update", working_directory=locked_consumer)
    assert all_apply.returncode == 0, all_apply.stderr
    assert "[sources.stale]" not in lock_file.read_text(encoding="utf-8")
