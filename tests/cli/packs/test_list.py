import json
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import read_head_commit, run_command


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


def test_list_aligns_packs_and_separates_sources_when_multiple_exist(
    *,
    path_consumer: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (source_work / "packs.toml").write_text(
        '[packs.python-core]\nchecks = ["sample-error"]\n\n'
        "[packs.empty]\nchecks = []\n",
        encoding="utf-8",
    )
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8")
        + f'\n[sources.extra]\npath = "{source_work.as_posix()}"\n',
        encoding="utf-8",
    )

    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"extra: {source_work}",
        "  extra/empty:       (no checks)",
        "  extra/python-core: sample-error",
        "",
        f"team: {source_work}",
        "  team/empty:       (no checks)",
        "  team/python-core: sample-error",
    ]


@pytest.mark.usefixtures("_write_tag_object_to_lock")
def test_list_rejects_the_lock_when_the_pin_is_a_tag_object(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    completed = run_rulepack("packs", "list", working_directory=locked_consumer)

    assert completed.returncode == 2
    assert "does not name its own commit" in completed.stderr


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
    assert f"{toml_input}: {toml_field}: " in completed.stderr
    assert toml_input.read_text(encoding="utf-8") == invalid


@pytest.mark.usefixtures("_write_invalid_pack_manifest")
def test_list_identifies_manifest_when_pack_name_is_invalid(
    *,
    bad_pack_name: str,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "list", working_directory=path_consumer)

    assert completed.returncode == 2
    assert "packs.toml" in completed.stderr
    assert repr(bad_pack_name) in completed.stderr
    assert "Traceback" not in completed.stderr


@pytest.mark.usefixtures("_set_cp1252_terminal_encoding", "_select_non_ascii_pack")
def test_list_escapes_a_pack_name_when_stdout_cannot_encode_it(
    path_consumer: Path,
) -> None:
    completed = run_command(
        [sys.executable, "-m", "rulepack", "packs", "list"], path_consumer
    )

    assert completed.returncode == 0, completed.stderr
    assert r"team/\u65e5\u672c" in completed.stdout


def test_help_describes_the_listing_json_when_asked_for_list_help(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    completed = run_rulepack("packs", "list", "--help")

    assert "Print each source's location, commit and packs as JSON." in " ".join(
        completed.stdout.split()
    )
