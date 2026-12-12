import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

from tests import publish_source, write_source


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
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    path = fresh_repository / ".rulepack.toml"
    path.write_text(
        'sources.local.path = "rules" # Keep this\n'
        'sources.other.path = "more-rules"\n'
        "scan.exclude = []\n",
        encoding="utf-8",
    )

    result = run_rulepack(
        "packs",
        "add",
        "team/python-core",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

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
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    settings = f'git = "{source_url}"\nref = "main"\n'
    (consumer / ".rulepack.toml").write_text(
        'packs = ["team/python-core", "other/python-core"]\n\n'
        f"[sources.team]\n{settings}\n[sources.other]\n{settings}",
        encoding="utf-8",
    )
    lock = consumer / "rulepack.lock"
    locked = run_rulepack("packs", "lock", working_directory=consumer)
    assert locked.returncode == 0, locked.stderr
    pins = tomllib.loads(lock.read_text(encoding="utf-8"))["sources"]
    assert pins.keys() == {"team", "other"}

    removed = run_rulepack(
        "packs", "remove", "team/python-core", working_directory=consumer
    )

    assert removed.returncode == 0, removed.stderr
    assert tomllib.loads(lock.read_text(encoding="utf-8"))["sources"] == {
        "other": pins["other"]
    }


def test_add_refuses_a_pack_when_the_source_lacks_one_of_its_checks(
    *,
    fresh_repository: Path,
    tmp_path: Path,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """#247: `packs add` must refuse what `lint` would refuse."""
    write_source(root=source_work, packs={"python-core": ["sample-error"]})
    # A pack that lists a check the source has no rule file for: write_source
    # copies a rule file for every check it is given, so this list is edited
    # afterwards.
    packs_toml = source_work / "packs.toml"
    packs_toml.write_text(
        packs_toml.read_text(encoding="utf-8").replace(
            '["sample-error"]', '["sample-error", "ghost-check"]'
        ),
        encoding="utf-8",
    )
    source_url = publish_source(source_work, tmp_path / "source.git")

    added = run_rulepack(
        "packs",
        "add",
        "team/python-core",
        "--source",
        f"team={source_url}@main",
        working_directory=fresh_repository,
    )

    assert added.returncode == 2
    assert "is missing check 'ghost-check'" in added.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()
