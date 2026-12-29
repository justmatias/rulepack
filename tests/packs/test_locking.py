from pathlib import Path

from rulepack.adapters.vcs.fake import FakeSourceVcs
from rulepack.config import resolve_config
from rulepack.core.models.packs import SourceRefs
from rulepack.core.ports import RuleEngine
from rulepack.packs import SourceLocker, read_lock


def test_upgrade_pins_the_newest_version_tag_when_the_source_has_one(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    config_file = tmp_path / ".rulepack.toml"
    config_file.write_text(
        '[sources.team]\ngit = "https://example.invalid/team.git"\nref = "v1.0.0"\n',
        encoding="utf-8",
    )
    config = resolve_config(start=tmp_path)
    commit = "1" * 40
    sources = FakeSourceVcs(
        refs=SourceRefs(branches={"main"}, tags={"v1.0.0", "v1.1.0"}),
        commits={"v1.1.0": commit},
        root=tmp_path,
    )
    assert not config.lock_file.exists()

    SourceLocker(config=config, sources=sources, engine=rule_engine).upgrade(
        names=[], dry_run=False
    )

    assert read_lock(config.lock_file).sources["team"].commit == commit
    assert 'ref = "v1.1.0"' in config_file.read_text(encoding="utf-8")
    assert sources.fetched == [commit]
