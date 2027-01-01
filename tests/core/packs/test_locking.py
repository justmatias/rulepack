from collections.abc import Callable

import pytest

from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.core.errors import ConfigError
from rulepack.core.models.config import GitSource, PackOverrides
from rulepack.core.models.packs import SourceUpgrade
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import PackDeps

from .conftest import TEAM_URL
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
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref=case.configured_ref)
    if case.locked_ref:
        lock_team(team=(case.locked_ref, OLD))
    before = fake_projects.read_lock(config.lock_file).sources.get("team")
    assert (before and before.commit) == (OLD if case.locked_ref else None)

    [change] = SourceLocker(config=config, deps=upgrade_deps(case.tags)).upgrade(
        names=[], dry_run=False
    )

    entry = fake_projects.read_lock(config.lock_file).sources["team"]
    assert (entry.ref, entry.commit) == (case.new_ref, case.new_commit)
    assert change.current == entry
    assert change.previous.ref == (case.locked_ref or case.configured_ref)
    moved_from = case.configured_ref if case.new_ref != case.configured_ref else None
    assert change.previous_config_ref == moved_from
    configured = fake_projects.resolve_config(start=config.root).values.sources["team"]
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
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref=ref)
    lock_team(team=(ref, COMMITS.get(ref, OLD)))
    lock_before = fake_projects.read_lock(config.lock_file)

    changes = SourceLocker(config=config, deps=upgrade_deps(tags)).upgrade(
        names=[], dry_run=False
    )

    assert changes == []
    assert fake_projects.read_lock(config.lock_file) == lock_before
    assert fake_projects.resolve_config(start=config.root) == config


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
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref=configured_ref)
    lock_team(team=(locked_ref, OLD))
    lock_before = fake_projects.read_lock(config.lock_file)

    changes = SourceLocker(
        config=config, deps=upgrade_deps({"v1.0.0", "v2.0.0"})
    ).upgrade(names=[], dry_run=True)

    assert [change.name for change in changes] == ["team"]
    assert fake_projects.read_lock(config.lock_file) == lock_before
    assert fake_projects.resolve_config(start=config.root) == config


def test_upgrade_moves_only_the_named_source_when_given_a_name(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(
        ref="main",
        extra_sources={"untouched": GitSource(git=TEAM_URL, ref="main")},
    )
    lock_team(team=("main", OLD), untouched=("main", OLD))
    pins_before = fake_projects.read_lock(config.lock_file).sources
    assert (pins_before["team"].commit, pins_before["untouched"].commit) == (
        OLD,
        OLD,
    )

    SourceLocker(config=config, deps=upgrade_deps(set())).upgrade(
        names=["team"], dry_run=False
    )

    pins = fake_projects.read_lock(config.lock_file).sources
    assert (pins["team"].commit, pins["untouched"].commit) == (COMMITS["main"], OLD)


def test_upgrade_fails_when_a_source_name_is_unknown(
    *,
    write_team_config: WriteTeamConfig,
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    locker = SourceLocker(
        config=write_team_config(ref="main"), deps=upgrade_deps(set())
    )

    with pytest.raises(ConfigError, match="no git source named unknown"):
        locker.upgrade(names=["unknown"], dry_run=False)


def test_upgrade_saves_nothing_when_an_overridden_check_disappears(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(
        ref="main", pack_overrides=PackOverrides(disable=["removed-check"])
    )
    lock_team(team=("main", OLD))
    lock_before = fake_projects.read_lock(config.lock_file)
    locker = SourceLocker(config=config, deps=upgrade_deps(set()))

    with pytest.raises(
        ConfigError, match="pack_overrides: unknown checks: removed-check"
    ):
        locker.upgrade(names=[], dry_run=False)

    assert fake_projects.read_lock(config.lock_file) == lock_before
    assert fake_projects.resolve_config(start=config.root) == config


def test_upgrade_drops_a_source_when_it_is_no_longer_configured(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref="main")
    lock_team(team=("main", COMMITS["main"]), removed=("main", OLD))
    assert "removed" in fake_projects.read_lock(config.lock_file).sources

    SourceLocker(config=config, deps=upgrade_deps(set())).upgrade(
        names=[], dry_run=False
    )

    assert list(fake_projects.read_lock(config.lock_file).sources) == ["team"]


def test_upgrade_only_reports_a_removed_source_when_dry_run(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref="main")
    lock_team(team=("main", COMMITS["main"]), removed=("main", OLD))
    lock_before = fake_projects.read_lock(config.lock_file)

    changes = SourceLocker(config=config, deps=upgrade_deps(set())).upgrade(
        names=[], dry_run=True
    )

    assert changes == [
        SourceUpgrade(
            name="removed", previous=lock_before.sources["removed"], current=None
        )
    ]
    assert fake_projects.read_lock(config.lock_file) == lock_before


@pytest.mark.parametrize(
    ("ref", "tags"),
    [
        pytest.param(OLD, set(), id="commit"),
        pytest.param("release-1", {"release-1", "v2.0.0"}, id="not-a-version-tag"),
    ],
)
def test_upgrade_pins_the_ref_when_it_is_unlocked_and_cannot_move(
    *,
    ref: str,
    tags: set[str],
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref=ref)
    assert fake_projects.read_lock(config.lock_file).sources == {}

    SourceLocker(config=config, deps=upgrade_deps(tags)).upgrade(
        names=[], dry_run=False
    )

    entry = fake_projects.read_lock(config.lock_file).sources["team"]
    assert (entry.ref, entry.commit) == (ref, COMMITS[ref])


def test_upgrade_syncs_the_unnamed_sources_when_given_a_name(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(
        ref="main",
        extra_sources={
            "matching": GitSource(git=TEAM_URL, ref="main"),
            "unlocked": GitSource(git=TEAM_URL, ref="main"),
        },
    )
    lock_team(team=("main", OLD), matching=("main", OLD), removed=("main", OLD))
    assert set(fake_projects.read_lock(config.lock_file).sources) == {
        "team",
        "matching",
        "removed",
    }

    SourceLocker(config=config, deps=upgrade_deps(set())).upgrade(
        names=["team"], dry_run=False
    )

    pins = fake_projects.read_lock(config.lock_file).sources
    assert {name: entry.commit for name, entry in pins.items()} == {
        "matching": OLD,
        "team": COMMITS["main"],
        "unlocked": COMMITS["main"],
    }


def test_lock_keeps_only_configured_pins_when_they_match(
    *,
    fake_projects: FakeProjectStore,
    write_team_config: WriteTeamConfig,
    lock_team: Callable[..., None],
    upgrade_deps: Callable[[set[str]], PackDeps],
) -> None:
    config = write_team_config(ref="main")
    lock_team(team=("main", OLD), removed=("main", OLD))
    assert set(fake_projects.read_lock(config.lock_file).sources) == {
        "team",
        "removed",
    }

    SourceLocker(config=config, deps=upgrade_deps(set())).lock()

    pins = fake_projects.read_lock(config.lock_file).sources
    assert {name: entry.commit for name, entry in pins.items()} == {"team": OLD}
