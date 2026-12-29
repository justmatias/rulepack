import tempfile
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rulepack.config import ConfigError, GitSource
from rulepack.packs import Lock, LockEntry
from rulepack.packs.sources import write_lock

from .conftest import LockEntryFactory


def test_lock_reads_back_what_it_wrote_when_names_and_urls_are_not_ascii(
    tmp_path: Path, lock_entry_factory: type[LockEntryFactory]
) -> None:
    lock = Lock(
        sources={
            "équipe 😀": lock_entry_factory.build(git="https://example.invalid/😀.git")
        }
    )
    path = tmp_path / "rulepack.lock"

    write_lock(path, lock)

    assert Lock.read(path) == lock


# Control characters, quotes and backslashes: what a TOML basic string must escape.
TOML_TEXTS = st.text(st.characters(categories=["Cc"]) | st.sampled_from('a."\\'))


@given(text=TOML_TEXTS)
@example(text="\x7f")
def test_lock_reads_back_what_it_wrote_when_values_hold_control_characters(
    text: str,
) -> None:
    entry = LockEntry(git=f"g{text}", ref=f"r{text}", commit="0" * 40)
    lock = Lock(sources={f"n{text}": entry})

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "rulepack.lock"
        write_lock(path, lock)

        assert Lock.read(path) == lock


def test_lock_keeps_its_committed_format_when_names_need_quoting(
    tmp_path: Path,
) -> None:
    lock = Lock(
        sources={
            "zeta": LockEntry(
                git="https://example.invalid/z", ref="v1", commit="1" * 40
            ),
            "team.rules": LockEntry(
                git='https://example.invalid/"q"\\', ref="main", commit="0" * 40
            ),
        }
    )
    path = tmp_path / "rulepack.lock"

    write_lock(path, lock)

    assert path.read_bytes() == (
        b"# Written by `rulepack packs lock`. Commit this file.\n"
        b"\n"
        b'[sources."team.rules"]\n'
        b'git = "https://example.invalid/\\"q\\"\\\\"\n'
        b'ref = "main"\n'
        b'commit = "0000000000000000000000000000000000000000"\n'
        b"\n"
        b"[sources.zeta]\n"
        b'git = "https://example.invalid/z"\n'
        b'ref = "v1"\n'
        b'commit = "1111111111111111111111111111111111111111"\n'
    )


def test_write_fails_when_the_folder_is_missing(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "rulepack.lock"

    with pytest.raises(FileNotFoundError):
        write_lock(path, Lock())


def test_read_lock_fails_when_a_source_value_starts_with_a_dash(
    invalid_source_lock: Path,
) -> None:
    with pytest.raises(ConfigError, match="must not start with"):
        Lock.read(invalid_source_lock)


def test_pin_for_fails_with_the_lock_message_when_the_lock_is_missing() -> None:
    source = GitSource(git="https://example.invalid/team.git", ref="main")

    with pytest.raises(ConfigError) as error:
        Lock().pin_for("team", source)

    assert str(error.value) == (
        "source 'team' is not in the lock; run `rulepack packs lock`"
    )


def test_pin_for_fails_with_the_lock_message_when_the_ref_changed(
    lock_entry_factory: type[LockEntryFactory],
) -> None:
    entry = lock_entry_factory.build(git="https://example.invalid/team.git", ref="main")

    with pytest.raises(ConfigError) as error:
        Lock(sources={"team": entry}).pin_for(
            "team", GitSource(git="https://example.invalid/team.git", ref="other")
        )

    assert str(error.value) == (
        "source 'team' changed since it was locked "
        "(https://example.invalid/team.git@main); run `rulepack packs lock`"
    )


def test_pin_for_hides_credentials_when_the_url_has_no_path(
    lock_entry_factory: type[LockEntryFactory],
) -> None:
    entry = lock_entry_factory.build(git="https://TOKEN@example.invalid", ref="main")

    with pytest.raises(ConfigError) as error:
        Lock(sources={"team": entry}).pin_for(
            "team", GitSource(git=entry.git, ref="other")
        )

    assert "TOKEN" not in str(error.value)
    assert "(https://example.invalid@main)" in str(error.value)
