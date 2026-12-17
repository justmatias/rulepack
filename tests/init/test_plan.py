import tomllib
from pathlib import Path

from rulepack.init import InitOptions, InitPlan


def test_init_config_keeps_checks_dir_unchanged_when_it_needs_escaping(
    tmp_path: Path, escaped_checks_dir: str
) -> None:
    plan = InitPlan.build(
        root=tmp_path,
        options=InitOptions(sources=[], packs=[], checks_dir=escaped_checks_dir),
    )

    assert tomllib.loads(plan.files[0].content)["checks_dir"] == escaped_checks_dir
