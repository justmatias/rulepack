import tomllib
from pathlib import Path

import pytest

from tests.e2e.helpers import CliProject, RunCommand

from .helpers import CREDENTIAL_URL, PackProject, PackSource


def test_list_reports_packs_and_the_locked_commit_when_asked_for_json(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    exit_code, payload = locked_project.run_json("packs", "list", "--json")

    assert exit_code == 0
    team = payload["team"]
    assert team["commit"] == pack_source.head
    assert team["packs"] == {"python-core": ["sample-error"]}

    listed = locked_project.run("packs", "list")
    assert f"@main ({team['commit']})" in listed.stdout.splitlines()[0]


def test_list_fails_with_the_lock_message_when_the_source_is_not_locked(
    consumer_project: PackProject,
) -> None:
    completed = consumer_project.run("packs", "list")

    assert completed.returncode == 2
    assert "run `rulepack packs lock`" in completed.stderr


def test_list_fails_with_the_lock_message_when_the_ref_changed_since_locking(
    locked_project: PackProject,
) -> None:
    locked_project.set_ref("v2")

    completed = locked_project.run("packs", "list")

    assert completed.returncode == 2
    assert "changed since it was locked" in completed.stderr
    assert "run `rulepack packs lock`" in completed.stderr


def test_list_reads_a_path_source_when_it_has_no_lock_entry(
    path_project: CliProject,
) -> None:
    exit_code, payload = path_project.run_json("packs", "list", "--json")

    assert exit_code == 0
    assert payload["team"]["commit"] is None
    assert not (path_project.root / "rulepack.lock").exists()


def test_list_fetches_the_locked_commit_when_no_ref_points_at_it(
    *,
    locked_project: PackProject,
    pack_source: PackSource,
    cache_directory: Path,
    tmp_path: Path,
) -> None:
    locked = tomllib.loads(locked_project.read_text("rulepack.lock"))
    pack_source.rewrite_history()
    cache_directory.rename(tmp_path / "evicted-cache")

    exit_code, payload = locked_project.run_json("packs", "list", "--json")

    assert exit_code == 0
    team = payload["team"]
    assert team["commit"] == locked["sources"]["team"]["commit"]
    assert "python-core" in team["packs"]


def test_list_reports_no_commit_when_a_locked_source_became_a_path(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    locked_project.write_text(
        ".rulepack.toml",
        f'[sources.team]\npath = "{pack_source.work.as_posix()}"\n',
    )

    exit_code, payload = locked_project.run_json("packs", "list", "--json")

    assert exit_code == 0
    assert payload["team"]["commit"] is None


def test_list_rejects_the_lock_when_the_commit_is_a_mutable_ref(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    locked_project.replace_text(
        relative="rulepack.lock", old=pack_source.head, new="main"
    )

    completed = locked_project.run("packs", "list")

    assert completed.returncode == 2
    assert "sources.team.commit" in completed.stderr


def test_list_aligns_packs_and_separates_sources_when_multiple_exist(
    path_project: CliProject, source_project: CliProject
) -> None:
    source_project.write_text(
        "packs.toml",
        '[packs.python-core]\nchecks = ["sample-error"]\n\n'
        "[packs.empty]\nchecks = []\n",
    )
    path_project.append_text(
        ".rulepack.toml",
        f'\n[sources.extra]\npath = "{source_project.root.as_posix()}"\n',
    )

    completed = path_project.run("packs", "list")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        f"extra: {source_project.root}",
        "  extra/empty:       (no checks)",
        "  extra/python-core: sample-error",
        "",
        f"team: {source_project.root}",
        "  team/empty:       (no checks)",
        "  team/python-core: sample-error",
    ]


def test_list_rejects_the_lock_when_the_pin_is_a_tag_object(
    locked_project: PackProject, pack_source: PackSource
) -> None:
    tag_object = pack_source.push_annotated_tag("v1.0.0")
    locked_project.replace_text(
        relative="rulepack.lock", old=pack_source.head, new=tag_object
    )

    completed = locked_project.run("packs", "list")

    assert completed.returncode == 2
    assert "does not name its own commit" in completed.stderr


def test_list_succeeds_when_toml_has_non_ascii_utf8(
    toml_input: Path, path_project: CliProject
) -> None:
    original = toml_input.read_bytes() if toml_input.exists() else b""
    valid = original + "\n# café\n".encode()
    toml_input.write_bytes(valid)

    completed = path_project.run("packs", "list")

    assert completed.returncode == 0, completed.stderr
    assert toml_input.read_bytes() == valid


def test_list_reports_the_file_when_toml_is_not_utf8(
    toml_input: Path, path_project: CliProject
) -> None:
    original = toml_input.read_bytes() if toml_input.exists() else b""
    invalid = original + b"\n# caf\xe9\n"
    toml_input.write_bytes(invalid)

    completed = path_project.run("packs", "list")

    assert completed.returncode == 2
    assert f"{toml_input}: expected UTF-8 encoded TOML" in completed.stderr
    assert "Traceback" not in completed.stderr
    assert toml_input.read_bytes() == invalid


def test_list_identifies_the_file_when_a_field_has_the_wrong_type(
    *, toml_input: Path, toml_field: str, path_project: CliProject
) -> None:
    invalid = f"{toml_field} = 1\n"
    toml_input.write_text(invalid, encoding="utf-8")

    completed = path_project.run("packs", "list")

    assert completed.returncode == 2
    assert f"{toml_input}: {toml_field}: " in completed.stderr
    assert toml_input.read_text(encoding="utf-8") == invalid


@pytest.mark.usefixtures("_write_invalid_pack_manifest")
def test_list_identifies_manifest_when_pack_name_is_invalid(
    bad_pack_name: str, path_project: CliProject
) -> None:
    completed = path_project.run("packs", "list")

    assert completed.returncode == 2
    assert "packs.toml" in completed.stderr
    assert repr(bad_pack_name) in completed.stderr
    assert "Traceback" not in completed.stderr


@pytest.mark.usefixtures("_select_non_ascii_pack")
def test_list_escapes_a_pack_name_when_stdout_cannot_encode_it(
    path_project: CliProject,
) -> None:
    completed = path_project.run("packs", "list", stdout_encoding="cp1252")

    assert completed.returncode == 0, completed.stderr
    assert r"team/\u65e5\u672c" in completed.stdout


def test_help_describes_the_listing_json_when_asked_for_list_help(
    run_rulepack: RunCommand,
) -> None:
    completed = run_rulepack("packs", "list", "--help")

    assert "Print each source's location, commit and packs as JSON." in " ".join(
        completed.stdout.split()
    )


@pytest.mark.usefixtures("_redirect_credential_url")
def test_list_hides_credentials_when_the_git_url_has_them(
    consumer_project: PackProject, pack_source: PackSource
) -> None:
    consumer_project.replace_text(
        relative=".rulepack.toml", old=pack_source.url, new=CREDENTIAL_URL
    )
    consumer_project.lock_at_ref("main")
    assert "TOKEN" in consumer_project.read_text("rulepack.lock")

    listed = consumer_project.run("packs", "list")
    exit_code, payload = consumer_project.run_json("packs", "list", "--json")

    assert exit_code == 0
    assert "team: https://example.invalid/repo.git@main" in listed.stdout
    assert "TOKEN" not in listed.stdout
    assert payload["team"]["git"] == "https://example.invalid/repo.git"
    assert "TOKEN" in consumer_project.read_text("rulepack.lock")
