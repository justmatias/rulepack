from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from rulepack.core.errors import ConfigError
from rulepack.core.models.packs import Lock, LockEntry
from tests.conftest import LockEntryFactory
from tests.helpers.integration import PROJECT_STORE


def test_lock_reads_back_what_it_wrote_when_names_and_urls_are_not_ascii(
    tmp_path: Path, lock_entry_factory: type[LockEntryFactory]
) -> None:
    lock = Lock(
        sources={
            "équipe 😀": lock_entry_factory.build(git="https://example.invalid/😀.git")
        }
    )
    path = tmp_path / "rulepack.lock"
    assert not path.exists()

    PROJECT_STORE.write_lock(path, lock)

    assert PROJECT_STORE.read_lock(path) == lock


# Control characters, quotes and backslashes: what a TOML basic string must escape.
TOML_TEXTS = st.text(st.characters(categories=["Cc"]) | st.sampled_from('a."\\'))


@pytest.mark.property
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(text=TOML_TEXTS)
@example(text="\x7f")
def test_lock_reads_back_what_it_wrote_when_values_hold_control_characters(
    tmp_path: Path, text: str
) -> None:
    entry = LockEntry(git=f"g{text}", ref=f"r{text}", commit="0" * 40)
    lock = Lock(sources={f"n{text}": entry})
    path = tmp_path / "rulepack.lock"
    path.unlink(missing_ok=True)
    assert not path.exists()

    PROJECT_STORE.write_lock(path, lock)

    assert PROJECT_STORE.read_lock(path) == lock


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
    assert not path.exists()

    PROJECT_STORE.write_lock(path, lock)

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
    assert not path.parent.exists()

    with pytest.raises(FileNotFoundError):
        PROJECT_STORE.write_lock(path, Lock())

    assert not path.exists()


def test_read_lock_fails_when_a_source_value_starts_with_a_dash(
    invalid_source_lock: Path,
) -> None:
    with pytest.raises(ConfigError, match="must not start with"):
        PROJECT_STORE.read_lock(invalid_source_lock)


def test_read_lock_fails_when_the_file_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "rulepack.lock"
    invalid = b"\xff"
    path.write_bytes(invalid)

    with pytest.raises(ConfigError) as error:
        PROJECT_STORE.read_lock(path)

    assert str(error.value) == f"{path}: expected UTF-8 encoded TOML"
    assert path.read_bytes() == invalid


def test_read_lock_fails_when_a_field_has_the_wrong_type(tmp_path: Path) -> None:
    path = tmp_path / "rulepack.lock"
    path.write_text("sources = 1\n", encoding="utf-8")

    with pytest.raises(ConfigError) as error:
        PROJECT_STORE.read_lock(path)

    assert str(error.value) == f"{path}: sources: Input should be a valid dictionary"
