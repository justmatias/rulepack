import tomllib
from pathlib import Path

from rulepack.init import plan


def test_init_config_keeps_checks_dir_unchanged_when_it_needs_escaping(
    tmp_path: Path, escaped_checks_dir: str
) -> None:
    config = plan.plan_layout(tmp_path, escaped_checks_dir, [])[0]

    assert tomllib.loads(config.content)["checks_dir"] == escaped_checks_dir
