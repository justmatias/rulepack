import pytest

from rulepack.config import ConfigError, PackOverrides, PackReference
from rulepack.packs import Pack
from rulepack.packs.checks import collect_pack_checks


def test_collect_pack_checks_names_both_packs_when_two_packs_define_the_same_check(
    team_pack: Pack,
) -> None:
    other_pack = team_pack.model_copy(
        update={"reference": PackReference(source="other", name="errors")}
    )

    with pytest.raises(ConfigError) as error:
        collect_pack_checks([team_pack, other_pack], PackOverrides())

    assert str(error.value) == (
        "check 'sample-error' is in pack 'team/python-core' "
        "and in pack 'other/errors'; select only one of them"
    )


def test_collect_pack_checks_fails_when_an_override_names_an_unknown_check(
    team_pack: Pack,
) -> None:
    with pytest.raises(ConfigError) as error:
        collect_pack_checks([team_pack], PackOverrides(disable=["no-such-check"]))

    assert str(error.value) == "pack_overrides: unknown checks: no-such-check"
