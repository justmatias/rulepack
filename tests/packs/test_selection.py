import json
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from tests import publish_source, write_source

from .helpers import UnbuildablePack, deny_replace


def test_round_trip_preserves_config_when_managing_pack_selection(
    *,
    fresh_repository: Path,
    tmp_path: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "extra": []})
    source_url = publish_source(source_work, tmp_path / "source.git")
    config = fresh_repository / ".rulepack.toml"
    config.write_text(
        "# Team config\n[scan]\nexclude = [] # Keep this\n", encoding="utf-8"
    )
    lock = fresh_repository / "rulepack.lock"
    arguments = [
        "team/python-core",
        "team/extra",
        "--source",
        f"team={source_url}@main",
    ]

    added = run_rulepack("packs", "add", *arguments, working_directory=fresh_repository)
    assert added.returncode == 0, added.stderr
    original = config.read_bytes(), lock.read_bytes()
    assert tomllib.loads(original[0].decode())["packs"] == [
        "team/python-core",
        "team/extra",
    ]
    assert b"# Team config" in original[0]
    assert b"exclude = [] # Keep this" in original[0]

    repeated = run_rulepack(
        "packs", "add", *arguments, working_directory=fresh_repository
    )
    assert repeated.returncode == 0, repeated.stderr
    assert (config.read_bytes(), lock.read_bytes()) == original

    removed = run_rulepack(
        "packs", "remove", "team/extra", working_directory=fresh_repository
    )
    assert removed.returncode == 0, removed.stderr
    assert lock.read_bytes() == original[1]
    assert tomllib.loads(config.read_text())["packs"] == ["team/python-core"]

    removed = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=fresh_repository
    )
    assert removed.returncode == 0, removed.stderr
    final_config = tomllib.loads(config.read_text())
    assert final_config["packs"] == []
    assert final_config.get("sources", {}) == {}
    assert final_config["scan"] == {"exclude": []}
    assert tomllib.loads(lock.read_text()) == {"sources": {}}


def test_add_preserves_files_when_a_pack_does_not_exist(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config = locked_consumer / ".rulepack.toml"
    lock = locked_consumer / "rulepack.lock"
    original = config.read_bytes(), lock.read_bytes()
    result = run_rulepack(
        "packs", "add", "team/missing", working_directory=locked_consumer
    )

    assert result.returncode == 2
    assert "has no pack 'missing'" in result.stderr
    assert (config.read_bytes(), lock.read_bytes()) == original


def test_add_preserves_files_when_a_pack_has_no_source(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config = locked_consumer / ".rulepack.toml"
    lock = locked_consumer / "rulepack.lock"
    original = config.read_bytes(), lock.read_bytes()
    result = run_rulepack(
        "packs", "add", "python-core", working_directory=locked_consumer
    )

    assert result.returncode == 2
    assert "pack 'python-core': select packs as '<source>/<pack>'" in result.stderr
    assert (config.read_bytes(), lock.read_bytes()) == original


def test_add_selects_every_pack_when_the_pack_is_a_wildcard(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack(
        "packs",
        "add",
        "team/*",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

    assert result.returncode == 0, result.stderr
    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert config["packs"] == ["team/*"]
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()


def test_add_preserves_files_when_the_source_conflicts(
    *,
    locked_consumer: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = locked_consumer / ".rulepack.toml"
    lock = locked_consumer / "rulepack.lock"
    original = config.read_bytes(), lock.read_bytes()
    result = run_rulepack(
        "packs",
        "add",
        "team/python-core",
        "--source",
        f"team={source_url}@other",
        working_directory=locked_consumer,
    )

    assert result.returncode == 2
    assert "already configured differently" in result.stderr
    assert (config.read_bytes(), lock.read_bytes()) == original


def test_add_lists_packs_without_saving_when_only_a_source_is_given(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack(
        "packs",
        "add",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

    assert result.returncode == 0, result.stderr
    assert "team/python-core: sample-error" in result.stdout
    assert not (fresh_repository / ".rulepack.toml").exists()
    assert not (fresh_repository / "rulepack.lock").exists()


def test_init_selects_the_requested_pack_when_a_source_is_given(
    *,
    fresh_repository: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack(
        "init",
        "--yes",
        "--source",
        f"team={source_url}@main",
        "--pack",
        "team/python-core",
        working_directory=fresh_repository,
    )

    assert result.returncode == 0, result.stderr
    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert config["packs"] == ["team/python-core"]
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()


def test_add_keeps_packs_at_top_level_when_existing_sources_use_dotted_keys(
    *,
    fresh_repository: Path,
    source_url: str,
    add_team_pack: Callable[[], subprocess.CompletedProcess[str]],
) -> None:
    path = fresh_repository / ".rulepack.toml"
    path.write_text(
        'sources.local.path = "rules" # Keep this\n'
        'sources.other.path = "more-rules"\n'
        "scan.exclude = []\n",
        encoding="utf-8",
    )

    result = add_team_pack()

    assert result.returncode == 0, result.stderr
    text = path.read_text(encoding="utf-8")
    assert 'sources.local.path = "rules" # Keep this' in text
    assert tomllib.loads(text) == {
        "packs": ["team/python-core"],
        "sources": {
            "local": {"path": "rules"},
            "other": {"path": "more-rules"},
            "team": {"git": source_url, "ref": "main"},
        },
        "scan": {"exclude": []},
    }


def test_add_fails_when_no_pack_or_source_is_given(
    fresh_repository: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    result = run_rulepack("packs", "add", working_directory=fresh_repository)

    assert result.returncode == 2
    assert "specify at least one pack or --source" in result.stderr


def test_remove_fails_when_the_name_has_no_source(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    result = run_rulepack(
        "packs", "remove", "python-core", working_directory=locked_consumer
    )

    assert result.returncode == 2
    assert "select packs as '<source>/<pack>'" in result.stderr


def test_remove_preserves_files_when_the_pack_is_not_selected(
    locked_consumer: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    config = locked_consumer / ".rulepack.toml"
    lock = locked_consumer / "rulepack.lock"
    original = config.read_bytes(), lock.read_bytes()

    result = run_rulepack(
        "packs", "remove", "team/extra", working_directory=locked_consumer
    )

    assert result.returncode == 0, result.stderr
    assert (config.read_bytes(), lock.read_bytes()) == original


def test_remove_keeps_other_pins_when_a_source_becomes_unused(
    *,
    consumer: Path,
    lock_file: Path,
    lock_selection: Callable[[str], dict[str, dict[str, str]]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    pins = lock_selection('packs = ["team/python-core"]\n')

    removed = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=consumer
    )

    assert removed.returncode == 0, removed.stderr
    assert tomllib.loads(lock_file.read_text(encoding="utf-8"))["sources"] == {
        "other": pins["other"]
    }


def test_add_preserves_files_when_the_source_cannot_build_the_pack(
    *,
    fresh_repository: Path,
    unbuildable_pack: UnbuildablePack,
    publish_manifest: Callable[[str], None],
    add_team_pack: Callable[[], subprocess.CompletedProcess[str]],
) -> None:
    publish_manifest(unbuildable_pack.manifest)
    config = fresh_repository / ".rulepack.toml"
    lock = fresh_repository / "rulepack.lock"
    assert not config.exists()
    assert not lock.exists()

    added = add_team_pack()

    assert added.returncode == 2
    assert unbuildable_pack.error in added.stderr
    assert not config.exists()
    assert not lock.exists()


def test_add_and_source_lint_report_the_same_error_when_a_listed_pack_cannot_build(
    *,
    source_work: Path,
    broken_listed_pack: UnbuildablePack,
    publish_manifest: Callable[[str], None],
    add_team_pack: Callable[[], subprocess.CompletedProcess[str]],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_manifest(broken_listed_pack.manifest)

    added = add_team_pack()
    linted = run_rulepack("packs", "validate", "--json", working_directory=source_work)

    findings = json.loads(linted.stdout)["packs"]["findings"]
    assert [
        finding.replace(f"'{source_work.name}/", "'team/") for finding in findings
    ] == [broken_listed_pack.error]
    assert f"rulepack: {broken_listed_pack.error}" in added.stderr.splitlines()


@pytest.mark.usefixtures("_write_invalid_pack_manifest")
def test_wildcard_fails_naming_manifest_when_pack_name_is_invalid(
    *,
    bad_pack_name: str,
    path_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", "team/*"),
        encoding="utf-8",
    )
    assert tomllib.loads(config.read_text(encoding="utf-8"))["packs"] == ["team/*"]

    linted = run_rulepack("lint", "--json", working_directory=path_consumer)

    assert linted.returncode == 2
    assert "packs.toml" in linted.stderr
    assert repr(bad_pack_name) in linted.stderr
    assert "Traceback" not in linted.stderr


def test_remove_prunes_only_unused_pins_when_pack_forms_are_mixed(
    *,
    consumer: Path,
    lock_file: Path,
    lock_selection: Callable[[str], dict[str, dict[str, str]]],
    publish_manifest: Callable[[str], str],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_manifest(
        '[packs.python-core]\nchecks = ["sample-error"]\n[packs.extra]\nchecks = []\n'
    )
    config = consumer / ".rulepack.toml"
    pins = lock_selection(
        "# Keep top comment\n"
        'packs = [{ source = "team", name = "python-core" }, "other/extra"]\n'
    )
    inline = {"source": "team", "name": "python-core"}
    assert tomllib.loads(config.read_text(encoding="utf-8"))["packs"] == [
        inline,
        "other/extra",
    ]

    removed_other = run_rulepack(
        "packs", "remove", "other/extra", working_directory=consumer
    )
    assert removed_other.returncode == 0, removed_other.stderr
    assert "# Keep top comment" in config.read_text(encoding="utf-8")
    assert tomllib.loads(config.read_text(encoding="utf-8"))["packs"] == [inline]
    assert tomllib.loads(lock_file.read_text(encoding="utf-8"))["sources"] == {
        "team": pins["team"]
    }

    removed_team = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=consumer
    )
    assert removed_team.returncode == 0, removed_team.stderr
    updated_config = tomllib.loads(config.read_text(encoding="utf-8"))
    assert updated_config["packs"] == []
    assert updated_config.get("sources", {}) == {}
    assert tomllib.loads(lock_file.read_text(encoding="utf-8")) == {"sources": {}}


def test_add_converges_when_interrupted_between_lock_and_config(
    *,
    fresh_repository: Path,
    tmp_path: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "extra": []})
    source_url = publish_source(source_work, tmp_path / "source.git")
    arguments = [
        "team/python-core",
        "team/extra",
        "--source",
        f"team={source_url}@main",
    ]
    config = fresh_repository / ".rulepack.toml"
    config.write_text("[scan]\nexclude = []\n", encoding="utf-8")
    lock = fresh_repository / "rulepack.lock"
    start = config.read_bytes(), lock.read_bytes() if lock.exists() else None
    untouched = tmp_path / "untouched"
    shutil.copytree(fresh_repository, untouched)

    # Failing the config rename interrupts add between its lock write and its
    # config write, on every platform.
    deny_replace(monkeypatch, config.name)
    interrupted = run_rulepack(
        "packs", "add", *arguments, working_directory=fresh_repository
    )
    monkeypatch.undo()
    assert interrupted.returncode != 0
    # add writes the lock first: it is updated while the config is untouched.
    assert config.read_bytes() == start[0]
    assert lock.read_bytes() != start[1]

    retried = run_rulepack(
        "packs", "add", *arguments, working_directory=fresh_repository
    )
    assert retried.returncode == 0, retried.stderr

    reference = run_rulepack("packs", "add", *arguments, working_directory=untouched)
    assert reference.returncode == 0, reference.stderr
    assert (config.read_bytes(), lock.read_bytes()) == (
        (untouched / ".rulepack.toml").read_bytes(),
        (untouched / "rulepack.lock").read_bytes(),
    )

    repeated = run_rulepack(
        "packs", "add", *arguments, working_directory=fresh_repository
    )
    assert repeated.returncode == 0, repeated.stderr
    assert (config.read_bytes(), lock.read_bytes()) == (
        (untouched / ".rulepack.toml").read_bytes(),
        (untouched / "rulepack.lock").read_bytes(),
    )


def test_remove_converges_when_interrupted_between_config_and_lock(
    *,
    fresh_repository: Path,
    tmp_path: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"]})
    source_url = publish_source(source_work, tmp_path / "source.git")
    arguments = ["team/python-core", "--source", f"team={source_url}@main"]
    added = run_rulepack("packs", "add", *arguments, working_directory=fresh_repository)
    assert added.returncode == 0, added.stderr

    config = fresh_repository / ".rulepack.toml"
    lock = fresh_repository / "rulepack.lock"
    start = config.read_bytes(), lock.read_bytes()
    untouched = tmp_path / "untouched"
    shutil.copytree(fresh_repository, untouched)

    # Removing the source's only pack makes its pin stale, so both files change;
    # failing the lock rename interrupts remove before its lock write.
    deny_replace(monkeypatch, lock.name)
    interrupted = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=fresh_repository
    )
    monkeypatch.undo()
    assert interrupted.returncode != 0
    # remove writes the config first: it is updated while the lock is untouched.
    assert config.read_bytes() != start[0]
    assert lock.read_bytes() == start[1]

    retried = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=fresh_repository
    )
    assert retried.returncode == 0, retried.stderr

    reference = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=untouched
    )
    assert reference.returncode == 0, reference.stderr
    assert (config.read_bytes(), lock.read_bytes()) == (
        (untouched / ".rulepack.toml").read_bytes(),
        (untouched / "rulepack.lock").read_bytes(),
    )
