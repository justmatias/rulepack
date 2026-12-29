from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import PackPorts
from tests.helpers.integration import PROJECT_STORE


def test_upgrade_pins_the_newest_version_tag_when_the_source_has_one(
    *,
    fake_pack_ports: PackPorts,
    fake_sources: FakeSourceVcs,
    team_config: ResolvedConfig,
) -> None:
    assert not PROJECT_STORE.read_lock(team_config.lock_file).sources

    SourceLocker(config=team_config, ports=fake_pack_ports).upgrade(
        names=[], dry_run=False
    )

    entry = PROJECT_STORE.read_lock(team_config.lock_file).sources["team"]
    assert (entry.ref, entry.commit) == ("v1.1.0", "1" * 40)
    configured = PROJECT_STORE.resolve_config(start=team_config.root)
    assert configured.values.sources["team"].model_dump()["ref"] == "v1.1.0"
    assert fake_sources.fetched == ["1" * 40, "1" * 40]
