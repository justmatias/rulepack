import tomllib
from pathlib import Path

import yaml
from hypothesis import HealthCheck, given, settings

from rulepack.init import PRE_COMMIT_CONFIG, PYPROJECT, files, plan, poe, pre_commit

from .helpers import PYPROJECTS, pre_commit_configs

VERSION = "1.2.3"


def test_init_config_keeps_checks_dir_unchanged_when_it_needs_escaping(
    tmp_path: Path, escaped_checks_dir: str
) -> None:
    config = plan.plan_layout(root=tmp_path, checks_dir=escaped_checks_dir, sources=[])[
        0
    ]

    assert tomllib.loads(config.content)["checks_dir"] == escaped_checks_dir


# Each example rewrites the same file, so sharing the directory is safe.
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(config=pre_commit_configs())
def test_pre_commit_plan_keeps_the_user_config_when_it_appends_the_hooks(
    tmp_path: Path, config: str
) -> None:
    (tmp_path / PRE_COMMIT_CONFIG).write_text(config, encoding="utf-8")
    before = yaml.safe_load(config)
    hooks = yaml.safe_load(files.render_template("pre-commit.yaml", version=VERSION))

    planned = pre_commit.plan_pre_commit(tmp_path, VERSION)

    assert planned.action == "append"
    assert yaml.safe_load(planned.content) == {
        **before,
        "repos": [*before["repos"], *hooks],
    }


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(pyproject=PYPROJECTS)
def test_poe_plan_keeps_the_user_pyproject_when_it_appends_the_tasks(
    tmp_path: Path, pyproject: str
) -> None:
    (tmp_path / PYPROJECT).write_text(pyproject, encoding="utf-8")
    template = tomllib.loads(
        files.render_template("poe-tasks.toml", table="tool.poe.tasks")
    )["tool"]["poe"]["tasks"]
    expected = tomllib.loads(pyproject)
    poe_table = expected.setdefault("tool", {}).setdefault("poe", {})
    poe_table["tasks"] = template | poe_table.get("tasks", {})

    planned = poe.plan_poe_tasks(tmp_path)

    assert planned.action == "append"
    assert tomllib.loads(planned.content) == expected
