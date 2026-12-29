from collections.abc import Callable

from rulepack.adapters.storage.fake import FakeProjectStore
from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.core.models.config import GitSource, PackSource, ResolvedConfig
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import PackPorts


def test_upgrade_pins_the_newest_version_tag_when_the_source_has_one(
    *,
    fake_pack_ports: PackPorts,
    fake_projects: FakeProjectStore,
    fake_sources: FakeSourceVcs,
    build_config: Callable[[PackSource], ResolvedConfig],
) -> None:
    config = build_config(
        GitSource(git="https://example.invalid/team.git", ref="v1.0.0")
    )
    assert not fake_projects.read_lock(config.lock_file).sources

    SourceLocker(config=config, ports=fake_pack_ports).upgrade(names=[], dry_run=False)

    entry = fake_projects.read_lock(config.lock_file).sources["team"]
    assert (entry.ref, entry.commit) == ("v1.1.0", "1" * 40)
    assert fake_projects.updated_refs == {"team": "v1.1.0"}
    assert fake_sources.fetched == ["1" * 40, "1" * 40]
