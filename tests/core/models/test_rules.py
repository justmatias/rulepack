from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.models.config import PackOverrides
from rulepack.core.models.rules import PackCheck, RuleSelection
from tests.helpers.pure import build_rule_document


def test_selection_excludes_a_pack_check_when_it_is_disabled(
    pack_checks: Callable[..., dict[str, PackCheck]],
) -> None:
    selected = RuleSelection.select(
        project_checks=[],
        local_ids=set(),
        checks=pack_checks("kept", "disabled"),
        user_checks=[],
        overrides=PackOverrides(disable=["disabled"]),
    )

    assert selected.selected == {"kept"}
    assert selected.exclusions == {"disabled": "disabled by pack_overrides.disable"}


def test_selection_replaces_a_pack_check_when_a_loaded_project_check_shares_its_id(
    *, tmp_path: Path, pack_checks: Callable[..., dict[str, PackCheck]]
) -> None:
    selected = RuleSelection.select(
        project_checks=[(tmp_path / "local.yml", build_rule_document("shared"))],
        local_ids={"shared"},
        checks=pack_checks("shared", "other"),
        user_checks=[],
        overrides=PackOverrides(),
    )

    assert selected.selected == {"other"}
    assert selected.exclusions == {"shared": "replaced by a project rule"}


@pytest.mark.parametrize(
    ("local_ids", "disable", "expected"),
    [
        (set(), [], [["personal"]]),
        ({"personal"}, [], []),
        (set(), ["pack-check"], [["pack-check", "personal"]]),
        ({"pack-check"}, ["pack-check"], [["personal"]]),
    ],
    ids=["pack-wins", "project-wins", "disabled-pack-yields", "project-beats-all"],
)
def test_selection_drops_a_personal_rule_when_a_running_check_shares_its_id(
    *,
    pack_checks: Callable[..., dict[str, PackCheck]],
    local_ids: set[str],
    disable: list[str],
    expected: list[list[str]],
) -> None:
    selected = RuleSelection.select(
        project_checks=[],
        local_ids=local_ids,
        checks=pack_checks("pack-check"),
        user_checks=[
            [build_rule_document("pack-check"), build_rule_document("personal")]
        ],
        overrides=PackOverrides(disable=disable),
    )

    assert [
        [document.id for document in documents] for documents in selected.user_checks
    ] == expected


def test_selection_keeps_a_personal_rule_when_the_pack_check_with_its_id_is_off(
    pack_checks: Callable[..., dict[str, PackCheck]],
) -> None:
    selected = RuleSelection.select(
        project_checks=[],
        local_ids=set(),
        checks=pack_checks("shared", bodies={"shared": {"severity": "off"}}),
        user_checks=[[build_rule_document("shared")]],
        overrides=PackOverrides(),
    )

    assert selected.selected == set()
    assert selected.exclusions == {"shared": "disabled by severity: off"}
    assert selected.user_checks == [[build_rule_document("shared")]]


def test_selection_drops_a_personal_rule_when_an_override_turns_an_off_check_on(
    pack_checks: Callable[..., dict[str, PackCheck]],
) -> None:
    selected = RuleSelection.select(
        project_checks=[],
        local_ids=set(),
        checks=pack_checks("shared", bodies={"shared": {"severity": "off"}}),
        user_checks=[[build_rule_document("shared")]],
        overrides=PackOverrides(severity={"shared": "error"}),
    )

    assert selected.selected == {"shared"}
    assert selected.user_checks == []


@pytest.mark.parametrize(
    ("local_ids", "expected"),
    [
        pytest.param({"shared"}, "replaced by a project rule", id="replaced"),
        pytest.param(set(), "disabled by pack_overrides.disable", id="disabled"),
    ],
)
def test_selection_gives_one_reason_when_an_off_check_is_also_excluded(
    *,
    pack_checks: Callable[..., dict[str, PackCheck]],
    local_ids: set[str],
    expected: str,
) -> None:
    selected = RuleSelection.select(
        project_checks=[],
        local_ids=local_ids,
        checks=pack_checks("shared", bodies={"shared": {"severity": "off"}}),
        user_checks=[],
        overrides=PackOverrides(disable=["shared"]),
    )

    assert selected.exclusions == {"shared": expected}
