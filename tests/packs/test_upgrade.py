import shutil
import subprocess
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path

import pytest

from tests.helpers import write_source

from .helpers import read_pin, read_selection_files


def test_upgrade_moves_to_the_newest_stable_version_when_ref_is_a_version(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v8.0.0")
    publish_tag("v9.0.0")
    newest = publish_tag("v10.0.0")
    publish_tag("v11.0.0-rc.1")
    publish_tag("v12")
    lock_at_ref("v8.0.0")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    pin = read_pin(consumer)
    assert (pin["ref"], pin["commit"]) == ("v10.0.0", newest)


def test_upgrade_moves_to_the_stable_version_when_ref_is_its_prerelease(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v2.0.0-rc.1")
    publish_tag("v2.0.0")
    lock_at_ref("v2.0.0-rc.1")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert read_pin(consumer)["ref"] == "v2.0.0"


def test_upgrade_keeps_the_version_when_every_stable_one_is_older(
    *,
    newest_ref: str,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag(newest_ref)
    publish_tag("v1.9.0")
    lock_at_ref(newest_ref)
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


@pytest.mark.usefixtures("_trace_git", "_lock_shared_sources")
def test_upgrade_refreshes_once_per_run_when_branch_and_tag_share_a_url(
    *,
    consumer: Path,
    git_trace: Path,
    publish_tag: Callable[[str], str],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    untouched = read_pin(consumer, "untouched")
    before = read_project_files()
    stable = publish_tag("v2.0.0")
    git_trace.write_text("", encoding="utf-8")

    preview = upgrade("team", "release", "--dry-run")

    assert preview.returncode == 0, preview.stderr
    assert read_project_files() == before
    preview_trace = git_trace.read_text(encoding="utf-8")
    assert preview_trace.count("git fetch --quiet --prune") == 1
    assert preview_trace.count("git for-each-ref '--format=%(refname)' refs/tags") == 1
    assert preview_trace.count("git for-each-ref '--format=%(refname)' refs/heads") == 1
    assert preview.stdout.splitlines() == [
        "Dry run (proposed changes):",
        f"- release: v1.0.0 ({untouched['commit']}) -> v2.0.0 ({stable})",
        f"- team: {untouched['commit']} -> {stable}",
        "  - team/python-core:",
        "    - no rule changes",
    ]
    newest = publish_tag("v3.0.0-rc.1")
    git_trace.write_text("", encoding="utf-8")

    completed = upgrade("team", "release")

    assert completed.returncode == 0, completed.stderr
    upgrade_trace = git_trace.read_text(encoding="utf-8")
    assert upgrade_trace.count("git fetch --quiet --prune") == 1
    assert upgrade_trace.count("git for-each-ref '--format=%(refname)' refs/tags") == 1
    assert upgrade_trace.count("git for-each-ref '--format=%(refname)' refs/heads") == 1
    assert read_pin(consumer)["commit"] == newest
    release = read_pin(consumer, "release")
    assert (release["ref"], release["commit"]) == ("v2.0.0", stable)
    assert read_pin(consumer, "untouched") == untouched


@pytest.mark.usefixtures("_trace_git", "_lock_distinct_sources")
def test_upgrade_isolates_ref_listings_when_sources_use_distinct_repositories(
    *,
    consumer: Path,
    git_trace: Path,
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    other_v1 = read_pin(consumer, "other")["commit"]
    team_v2 = publish_tag("v2.0.0")
    git_trace.write_text("", encoding="utf-8")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    trace = git_trace.read_text(encoding="utf-8")
    assert trace.count("git for-each-ref '--format=%(refname)' refs/tags") == 2
    assert trace.count("git for-each-ref '--format=%(refname)' refs/heads") == 2
    assert {
        name: (read_pin(consumer, name)["ref"], read_pin(consumer, name)["commit"])
        for name in ("team", "team_alias", "other", "other_alias")
    } == {
        "team": ("v2.0.0", team_v2),
        "team_alias": ("v2.0.0", team_v2),
        "other": ("v1.0.0", other_v1),
        "other_alias": ("v1.0.0", other_v1),
    }


def test_upgrade_pins_the_newest_commit_when_ref_is_a_branch(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref("main")
    newest = publish_tag("v1.0.0")

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    pin = read_pin(consumer)
    assert (pin["ref"], pin["commit"]) == ("main", newest)


def test_upgrade_leaves_the_source_alone_when_ref_is_a_commit(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    lock_at_ref(publish_tag("v1.0.0"))
    publish_tag("v2.0.0")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert read_project_files() == before


def test_upgrade_leaves_the_source_alone_when_ref_is_another_tag(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1")
    lock_at_ref("v1")
    publish_tag("v2.0.0")
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert read_project_files() == before


def test_upgrade_prints_rule_changes_and_writes_nothing_when_dry_run(
    *,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    old = publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    write_source(
        root=source_work, packs={"python-core": ["sample-error", "sample-warning"]}
    )
    new = publish_tag("v2.0.0")
    before = read_project_files()

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Dry run (proposed changes):",
        f"- team: v1.0.0 ({old}) -> v2.0.0 ({new})",
        "  - team/python-core:",
        "    - added: sample-warning",
    ]
    assert read_project_files() == before


def test_upgrade_prints_a_new_pack_when_the_selection_is_a_wildcard(
    *,
    consumer: Path,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", "team/*"),
        encoding="utf-8",
    )
    old = publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"], "style": ["sample-warning"]},
    )
    new = publish_tag("v2.0.0")

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Dry run (proposed changes):",
        f"- team: v1.0.0 ({old}) -> v2.0.0 ({new})",
        "  - team/python-core:",
        "    - no rule changes",
        "  - team/style:",
        "    - added: sample-warning",
    ]


def test_upgrade_prints_a_removed_pack_when_the_selection_is_a_wildcard(
    *,
    consumer: Path,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", "team/*"),
        encoding="utf-8",
    )
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"], "retired": ["sample-warning"]},
    )
    old = publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    write_source(root=source_work, packs={"python-core": ["sample-error"]})
    new = publish_tag("v2.0.0")

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Dry run (proposed changes):",
        f"- team: v1.0.0 ({old}) -> v2.0.0 ({new})",
        "  - team/python-core:",
        "    - no rule changes",
        "  - team/retired: missing from proposed commit",
        "    - removed: sample-warning",
    ]


def test_upgrade_reports_no_rule_diff_when_the_old_pack_is_malformed(
    *,
    consumer: Path,
    publish_old_pin: Callable[[str | None], str],
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    old = publish_old_pin('[packs.python-core]\nchecks = ["missing"]\n')
    new = publish_tag("v2.0.0")
    assert read_pin(consumer)["commit"] == old

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Upgraded:",
        f"- team: v1.0.0 ({old}) -> v2.0.0 ({new})",
        "  - rule diff unavailable: pack 'team/python-core' is missing check 'missing'",
        "  - team/python-core:",
        "    - checks: sample-error",
    ]
    assert read_pin(consumer)["commit"] == new


def test_upgrade_prints_every_rule_as_added_when_the_old_pin_lacks_the_pack(
    *,
    old_manifest: str | None,
    publish_old_pin: Callable[[str | None], str],
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    old = publish_old_pin(old_manifest)
    new = publish_tag("v2.0.0")

    completed = upgrade("--dry-run")

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "Dry run (proposed changes):",
        f"- team: v1.0.0 ({old}) -> v2.0.0 ({new})",
        "  - team/python-core:",
        "    - added: sample-error",
    ]


def test_upgrade_changes_nothing_when_run_twice(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    publish_tag("v2.0.0")
    assert "team: v1.0.0" in upgrade().stdout
    before = read_project_files()

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "Nothing to upgrade.\n"
    assert read_project_files() == before


def test_upgrade_moves_only_the_named_source_when_given_a_name(
    *,
    consumer: Path,
    source_url: str,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    with (consumer / ".rulepack.toml").open("a", encoding="utf-8") as stream:
        stream.write(f'\n[sources.other]\ngit = "{source_url}"\nref = "v1.0.0"\n')
    lock_at_ref("v1.0.0")
    publish_tag("v2.0.0")

    completed = upgrade("other")

    assert completed.returncode == 0, completed.stderr
    assert read_pin(consumer, "other")["ref"] == "v2.0.0"
    assert read_pin(consumer, "team")["ref"] == "v1.0.0"


def test_upgrade_keeps_comments_when_it_writes_the_config(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    publish_tag("v2.0.0")
    config = consumer / ".rulepack.toml"
    commented = config.read_bytes().replace(
        b'ref = "v1.0.0"', b'# Our rules\nref = "v1.0.0"  # pinned'
    )
    config.write_bytes(commented)

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert config.read_bytes() == commented.replace(b"v1.0.0", b"v2.0.0")


def test_upgrade_updates_the_lock_when_only_the_config_has_the_newest_version(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    newest = publish_tag("v2.0.0")
    config = consumer / ".rulepack.toml"
    config.write_bytes(config.read_bytes().replace(b"v1.0.0", b"v2.0.0"))

    completed = upgrade()

    assert completed.returncode == 0, completed.stderr
    assert read_pin(consumer)["commit"] == newest


def test_upgrade_fails_without_writing_when_a_source_name_is_unknown(
    *,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    before = read_project_files()

    completed = upgrade("missing")

    assert completed.returncode == 2
    assert "no git source named missing" in completed.stderr
    assert read_project_files() == before


def test_upgrade_preview_matches_apply_and_preserves_files_when_pack_fails(
    *,
    source_work: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    read_project_files: Callable[[], list[bytes]],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    write_source(
        root=source_work,
        packs={},
        manifest='[packs.python-core]\nchecks = ["missing-check"]\n',
    )
    publish_tag("v2.0.0")
    before = read_project_files()

    preview = upgrade("--dry-run")
    applied = upgrade()

    assert preview.returncode == 2
    assert applied.returncode == 2
    assert preview.stderr == applied.stderr
    assert "missing check 'missing-check'" in applied.stderr
    assert read_project_files() == before


def test_upgrade_reports_the_pending_changes_when_retried_after_an_interrupted_lock_write(
    *,
    consumer: Path,
    publish_tag: Callable[[str], str],
    lock_at_ref: Callable[[str], None],
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    block_rename: Callable[[str], AbstractContextManager[None]],
) -> None:
    publish_tag("v1.0.0")
    lock_at_ref("v1.0.0")
    publish_tag("v2.0.0")
    start = read_selection_files(consumer)
    twin = shutil.copytree(consumer, consumer.with_name("twin"))

    with block_rename("rulepack.lock"):
        interrupted = run_rulepack("packs", "upgrade", working_directory=consumer)

    assert interrupted.returncode != 0
    config, lock = read_selection_files(consumer)
    assert config != start[0]
    assert lock == start[1]
    retried = run_rulepack("packs", "upgrade", working_directory=consumer)
    expected = run_rulepack("packs", "upgrade", working_directory=twin)
    assert retried.returncode == 0, retried.stderr
    assert "team: v1.0.0" in retried.stdout
    assert retried.stdout == expected.stdout
    assert read_selection_files(consumer) == read_selection_files(twin)
    repeated = run_rulepack("packs", "upgrade", working_directory=consumer)
    assert repeated.stdout == "Nothing to upgrade.\n"
    dry_repeated = run_rulepack(
        "packs", "upgrade", "--dry-run", working_directory=consumer
    )
    assert dry_repeated.stdout == "Dry run: nothing to upgrade.\n"
    assert read_selection_files(consumer) == read_selection_files(twin)


def test_upgrade_recovers_when_previous_yaml_is_malformed(
    *,
    consumer: Path,
    source_work: Path,
    publish_old_pin: Callable[[str | None], str],
    publish_tag: Callable[[str], str],
    upgrade: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    (source_work / "lint/rules/sample-error.yml").write_text("id: [", encoding="utf-8")
    old = publish_old_pin('[packs.python-core]\nchecks = ["sample-error"]\n')
    new = publish_tag("v2.0.0")
    assert read_pin(consumer)["commit"] == old

    preview = upgrade("--dry-run")
    assert preview.returncode == 0, preview.stderr
    assert "rule diff unavailable" in preview.stdout
    assert read_pin(consumer)["commit"] == old

    applied = upgrade()
    assert applied.returncode == 0, applied.stderr
    assert applied.stdout.splitlines()[0] == "Upgraded:"
    assert preview.stdout.splitlines()[0] == "Dry run (proposed changes):"
    assert applied.stdout.splitlines()[1:] == preview.stdout.splitlines()[1:]
    assert read_pin(consumer)["commit"] == new
