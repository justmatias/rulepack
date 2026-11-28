import tomllib
from pathlib import Path

from tests.rulepack.packs.helpers import publish_source


def test_init_writes_the_source_and_the_lock_when_a_source_is_given(
    fresh_repository: Path, source_url: str, run_rulepack
):
    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert completed.returncode == 0, completed.stderr
    assert config["sources"] == {"team": {"git": source_url, "ref": "main"}}
    assert config["packs"] == []
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()


def test_init_keeps_sgconfig_at_the_top_level_when_checks_and_sources_are_given(
    fresh_repository: Path, source_url: str, run_rulepack
):
    completed = run_rulepack(
        "init", "--yes", "--checks-dir", "lint",
        "--source", f"team={source_url}@main",
        working_directory=fresh_repository,
    )  # fmt: skip

    config = tomllib.loads((fresh_repository / ".rulepack.toml").read_text())
    assert completed.returncode == 0, completed.stderr
    assert config["sgconfig"] == "lint/sgconfig.yml"
    assert set(config["sources"]["team"]) == {"git", "ref"}


def test_init_rejects_the_source_when_it_has_no_ref(
    fresh_repository: Path, source_url: str, run_rulepack
):
    completed = run_rulepack(
        "init", "--yes", "--source", f"team={source_url}",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "must look like <name>=<git url>@<ref>" in completed.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()


def test_init_rejects_the_sources_when_two_share_a_name(
    fresh_repository: Path, source_url: str, run_rulepack
):
    completed = run_rulepack(
        "init", "--yes",
        "--source", f"team={source_url}@main", "--source", f"team={source_url}@v1",
        working_directory=fresh_repository,
    )  # fmt: skip

    assert completed.returncode == 2
    assert "--source names must be unique: team" in completed.stderr
    assert not (fresh_repository / ".rulepack.toml").exists()


def test_init_finishes_the_lock_when_rerun_after_a_failed_fetch(
    fresh_repository: Path, source_work: Path, tmp_path: Path, run_rulepack
):
    bare = tmp_path / "later.git"
    source = f"team={bare.as_uri()}@main"
    failed = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )
    publish_source(source_work, bare)

    retried = run_rulepack(
        "init", "--yes", "--source", source, working_directory=fresh_repository
    )

    assert failed.returncode == 2
    assert retried.returncode == 0, retried.stderr
    assert "[sources.team]" in (fresh_repository / "rulepack.lock").read_text()
