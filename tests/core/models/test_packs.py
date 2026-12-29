import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource
from rulepack.core.models.packs import Lock
from tests.conftest import LockEntryFactory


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
