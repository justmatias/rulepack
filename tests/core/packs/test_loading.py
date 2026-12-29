from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import PackSource, PathSource, ResolvedConfig
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import PackPorts
from tests.helpers.integration import PROJECT_STORE, write_source


def test_load_pack_checks_runs_every_pack_of_the_source_when_selection_is_a_wildcard(
    *,
    path_consumer: Path,
    source_work: Path,
    rewrite_path_config: Callable[..., None],
    pack_ports: PackPorts,
) -> None:
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"], "style": ["sample-warning"]},
    )
    rewrite_path_config(old="team/python-core", new="team/*")

    checks = load_pack_checks(
        config=PROJECT_STORE.resolve_config(start=path_consumer),
        ports=pack_ports,
    )

    assert {check_id: check.pack for check_id, check in checks.items()} == {
        "sample-error": "team/python-core",
        "sample-warning": "team/style",
    }


def test_load_pack_checks_fails_when_the_selected_source_is_unknown(
    *,
    path_consumer: Path,
    rewrite_path_config: Callable[..., None],
    pack_ports: PackPorts,
) -> None:
    rewrite_path_config(old="team/python-core", new="missing/python-core")

    with pytest.raises(ConfigError) as error:
        load_pack_checks(
            config=PROJECT_STORE.resolve_config(start=path_consumer),
            ports=pack_ports,
        )

    assert str(error.value) == "pack 'missing/python-core': no source named 'missing'"


def test_load_pack_checks_names_both_packs_when_two_packs_define_the_same_check(
    *,
    path_consumer: Path,
    source_work: Path,
    rewrite_path_config: Callable[..., None],
    pack_ports: PackPorts,
) -> None:
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"], "errors": ["sample-error"]},
    )
    rewrite_path_config(old="team/python-core", new="team/*")

    with pytest.raises(ConfigError) as error:
        load_pack_checks(
            config=PROJECT_STORE.resolve_config(start=path_consumer),
            ports=pack_ports,
        )

    assert str(error.value) == (
        "check 'sample-error' is in pack 'team/python-core' "
        "and in pack 'team/errors'; select only one of them"
    )


@pytest.mark.parametrize(
    "unknown_check_override",
    ['disable = ["missing"]', 'severity = { missing = "warning" }'],
    ids=["disable", "severity"],
)
@pytest.mark.parametrize(
    "empty_pack_selection", ["[]", '["team/*"]'], ids=["empty", "wildcard"]
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_load_pack_checks_rejects_overrides_when_no_packs_are_selected(
    *,
    empty_pack_selection: str,
    unknown_check_override: str,
    path_consumer: Path,
    source_work: Path,
    rewrite_path_config: Callable[..., None],
    pack_ports: PackPorts,
) -> None:
    write_source(root=source_work, packs={})
    rewrite_path_config(
        old='["team/python-core"]',
        new=empty_pack_selection,
        append=f"\n[pack_overrides]\n{unknown_check_override}\n",
    )

    with pytest.raises(ConfigError) as error:
        load_pack_checks(
            config=PROJECT_STORE.resolve_config(start=path_consumer),
            ports=pack_ports,
        )

    assert str(error.value) == "pack_overrides: unknown checks: missing"


def test_load_pack_checks_reads_the_catalog_store_when_the_source_is_a_path(
    *,
    fake_pack_ports: PackPorts,
    build_config: Callable[[PackSource], ResolvedConfig],
    tmp_path: Path,
) -> None:
    config = build_config(PathSource(path=tmp_path))

    checks = load_pack_checks(config=config, ports=fake_pack_ports)

    assert {check_id: check.pack for check_id, check in checks.items()} == {
        "sample-error": "team/core"
    }
