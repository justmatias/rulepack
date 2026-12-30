from collections.abc import Callable

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import PackOverrides, ResolvedConfig
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import PackDeps


def test_load_pack_checks_runs_every_pack_of_the_source_when_selection_is_a_wildcard(
    *,
    build_path_config: Callable[..., ResolvedConfig],
    build_path_pack_deps: Callable[..., PackDeps],
) -> None:
    deps = build_path_pack_deps(
        packs={"python-core": ["sample-error"], "style": ["sample-warning"]}
    )

    checks = load_pack_checks(config=build_path_config(packs=["team/*"]), deps=deps)

    assert {check_id: check.pack for check_id, check in checks.items()} == {
        "sample-error": "team/python-core",
        "sample-warning": "team/style",
    }


def test_load_pack_checks_fails_when_the_selected_source_is_unknown(
    *,
    build_path_config: Callable[..., ResolvedConfig],
    build_path_pack_deps: Callable[..., PackDeps],
) -> None:
    deps = build_path_pack_deps(packs={"python-core": ["sample-error"]})

    with pytest.raises(ConfigError) as error:
        load_pack_checks(
            config=build_path_config(packs=["missing/python-core"]), deps=deps
        )

    assert str(error.value) == "pack 'missing/python-core': no source named 'missing'"


def test_load_pack_checks_names_both_packs_when_two_packs_define_the_same_check(
    *,
    build_path_config: Callable[..., ResolvedConfig],
    build_path_pack_deps: Callable[..., PackDeps],
) -> None:
    deps = build_path_pack_deps(
        packs={"python-core": ["sample-error"], "errors": ["sample-error"]}
    )

    with pytest.raises(ConfigError) as error:
        load_pack_checks(config=build_path_config(packs=["team/*"]), deps=deps)

    assert str(error.value) == (
        "check 'sample-error' is in pack 'team/python-core' "
        "and in pack 'team/errors'; select only one of them"
    )


@pytest.mark.parametrize(
    "pack_overrides",
    [
        PackOverrides(disable=["missing"]),
        PackOverrides(severity={"missing": "warning"}),
    ],
    ids=["disable", "severity"],
)
@pytest.mark.parametrize(
    "empty_pack_selection", [[], ["team/*"]], ids=["empty", "wildcard"]
)
def test_load_pack_checks_rejects_overrides_when_no_packs_are_selected(
    *,
    empty_pack_selection: list[str],
    pack_overrides: PackOverrides,
    build_path_config: Callable[..., ResolvedConfig],
    build_path_pack_deps: Callable[..., PackDeps],
) -> None:
    deps = build_path_pack_deps(packs={})
    config = build_path_config(
        packs=empty_pack_selection, pack_overrides=pack_overrides
    )

    with pytest.raises(ConfigError) as error:
        load_pack_checks(config=config, deps=deps)

    assert str(error.value) == "pack_overrides: unknown checks: missing"


@pytest.mark.parametrize(
    ("packs", "expected_error"),
    [
        pytest.param(
            {"renamed": ["sample-error"]},
            "source 'team' has no pack 'python-core'",
            id="missing-pack",
        ),
        pytest.param(
            {"python-core": ["sample-error", "typo-check"]},
            "pack 'team/python-core' is missing check 'typo-check'",
            id="missing-check",
        ),
        pytest.param(
            {"python-core": ["sample-error", "sample-error"]},
            "pack 'team/python-core' lists check 'sample-error' twice",
            id="repeated-check",
        ),
    ],
)
def test_load_pack_checks_names_the_fault_when_a_selected_pack_cannot_be_built(
    *,
    packs: dict[str, list[str]],
    expected_error: str,
    build_path_config: Callable[..., ResolvedConfig],
    build_path_pack_deps: Callable[..., PackDeps],
) -> None:
    deps = build_path_pack_deps(packs=packs, checks=("sample-error",))

    with pytest.raises(ConfigError) as error:
        load_pack_checks(config=build_path_config(), deps=deps)

    assert str(error.value) == expected_error
