from collections.abc import Callable

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import PackPorts
from tests.helpers.integration import PROJECT_STORE

from .helpers import COMMITS, UpgradeCase, WriteTeamConfig

OLD = "a" * 40


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            UpgradeCase(
                configured_ref="main",
                locked_ref="main",
                tags=set(),
                new_ref="main",
                new_commit=COMMITS["main"],
            ),
            id="branch-moved",
        ),
        pytest.param(
            UpgradeCase(
                configured_ref="v8.0.0",
                locked_ref="v8.0.0",
                tags={"v8.0.0", "v9.0.0", "v10.0.0", "v11.0.0-rc.1", "v12"},
                new_ref="v10.0.0",
                new_commit=COMMITS["v10.0.0"],
            ),
            id="newest-stable-version",
        ),
        pytest.param(
            UpgradeCase(
                configured_ref="v2.0.0-rc.1",
                locked_ref="v2.0.0-rc.1",
                tags={"v2.0.0-rc.1", "v2.0.0"},
                new_ref="v2.0.0",
                new_commit=COMMITS["v2.0.0"],
            ),
            id="prerelease-to-stable",
        ),
        pytest.param(
            UpgradeCase(
                configured_ref="main",
                locked_ref=None,
                tags=set(),
                new_ref="main",
                new_commit=COMMITS["main"],
            ),
            id="unlocked-branch",
        ),
        pytest.param(
            UpgradeCase(
                configured_ref="v1.0.0",
                locked_ref=None,
                tags={"v1.0.0", "v2.0.0"},
                new_ref="v2.0.0",
                new_commit=COMMITS["v2.0.0"],
            ),
            id="unlocked-version",
        ),
        # The lock already pins the newest tag, which keeps its locked commit.
        pytest.param(
            UpgradeCase(
                configured_ref="v1.0.0",
                locked_ref="v2.0.0",
                tags={"v1.0.0", "v2.0.0"},
                new_ref="v2.0.0",
                new_commit=OLD,
            ),
            id="config-behind-lock",
        ),
    ],
)
def test_upgrade_moves_the_config_and_lock_when_a_newer_pin_exists(
    *,
    case: UpgradeCase,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_ports: Callable[[set[str]], PackPorts],
) -> None:
    config = write_team_config(case.configured_ref)
    if case.locked_ref:
        lock_team(team=(case.locked_ref, OLD))
    before = PROJECT_STORE.read_lock(config.lock_file).sources.get("team")
    assert (before and before.commit) == (OLD if case.locked_ref else None)

    [change] = SourceLocker(config=config, ports=upgrade_ports(case.tags)).upgrade(
        names=[], dry_run=False
    )

    entry = PROJECT_STORE.read_lock(config.lock_file).sources["team"]
    assert (entry.ref, entry.commit) == (case.new_ref, case.new_commit)
    assert change.current == entry
    assert change.previous.ref == (case.locked_ref or case.configured_ref)
    moved_from = case.configured_ref if case.new_ref != case.configured_ref else None
    assert change.previous_config_ref == moved_from
    configured = PROJECT_STORE.resolve_config(start=config.root).values.sources["team"]
    assert isinstance(configured, GitSource)
    assert configured.ref == case.new_ref


@pytest.mark.parametrize(
    ("ref", "tags"),
    [
        pytest.param("main", set(), id="latest-commit"),
        pytest.param("v2.0.0", {"v2.0.0", "v1.9.0"}, id="only-older-versions"),
        pytest.param("release-1", {"release-1", "v2.0.0"}, id="not-a-version-tag"),
    ],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_upgrade_changes_nothing_when_the_locked_ref_cannot_move(
    *,
    ref: str,
    tags: set[str],
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_ports: Callable[[set[str]], PackPorts],
    read_project_bytes: Callable[[], list[bytes]],
) -> None:
    config = write_team_config(ref)
    lock_team(team=(ref, COMMITS.get(ref, OLD)))
    before = read_project_bytes()

    changes = SourceLocker(config=config, ports=upgrade_ports(tags)).upgrade(
        names=[], dry_run=False
    )

    assert changes == []
    assert read_project_bytes() == before


@pytest.mark.parametrize(
    ("configured_ref", "locked_ref"),
    [("main", "main"), ("v1.0.0", "v2.0.0")],
    ids=["commit-change", "config-ref-only"],
)
# pylint: disable-next=too-many-arguments  # parametrized cases plus fixtures
def test_upgrade_writes_nothing_when_dry_run(
    *,
    configured_ref: str,
    locked_ref: str,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_ports: Callable[[set[str]], PackPorts],
    read_project_bytes: Callable[[], list[bytes]],
) -> None:
    config = write_team_config(configured_ref)
    lock_team(team=(locked_ref, OLD))
    before = read_project_bytes()

    changes = SourceLocker(
        config=config, ports=upgrade_ports({"v1.0.0", "v2.0.0"})
    ).upgrade(names=[], dry_run=True)

    assert [change.name for change in changes] == ["team"]
    assert read_project_bytes() == before


def test_upgrade_moves_only_the_named_source_when_given_a_name(
    *,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_ports: Callable[[set[str]], PackPorts],
) -> None:
    config = write_team_config(
        "main",
        extra='\n[sources.untouched]\ngit = "https://example.invalid/team.git"\n'
        'ref = "main"\n',
    )
    lock_team(team=("main", OLD), untouched=("main", OLD))

    SourceLocker(config=config, ports=upgrade_ports(set())).upgrade(
        names=["team"], dry_run=False
    )

    pins = PROJECT_STORE.read_lock(config.lock_file).sources
    assert (pins["team"].commit, pins["untouched"].commit) == (COMMITS["main"], OLD)


def test_upgrade_fails_when_a_source_name_is_unknown(
    *,
    write_team_config: WriteTeamConfig,
    upgrade_ports: Callable[[set[str]], PackPorts],
) -> None:
    locker = SourceLocker(config=write_team_config("main"), ports=upgrade_ports(set()))

    with pytest.raises(ConfigError, match="no git source named unknown"):
        locker.upgrade(names=["unknown"], dry_run=False)


def test_upgrade_saves_nothing_when_an_overridden_check_disappears(
    *,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_ports: Callable[[set[str]], PackPorts],
    read_project_bytes: Callable[[], list[bytes]],
) -> None:
    config = write_team_config(
        "main", extra='\n[pack_overrides]\ndisable = ["removed-check"]\n'
    )
    lock_team(team=("main", OLD))
    before = read_project_bytes()
    locker = SourceLocker(config=config, ports=upgrade_ports(set()))

    with pytest.raises(
        ConfigError, match="pack_overrides: unknown checks: removed-check"
    ):
        locker.upgrade(names=[], dry_run=False)

    assert read_project_bytes() == before
