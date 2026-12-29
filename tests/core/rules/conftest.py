import contextlib
from pathlib import Path

import pytest

from rulepack.adapters.runtime import measure_phase
from rulepack.config import resolve_config
from rulepack.core.models.rules import RuleDescription, RuleSelection
from rulepack.core.ports import PreparedScanner, RuleEngine, SourceVcs
from rulepack.core.rules import describe_rules, open_lint_scanner
from rulepack.packs import load_pack_checks
from tests.helpers import write_source

from .helpers import DescribeProject, OpenScanner


@pytest.fixture
def describe_project(source_vcs: SourceVcs, rule_engine: RuleEngine) -> DescribeProject:
    """Load a project's packs and describe its rules, as `config --rules` does."""

    def describe(project: Path) -> list[RuleDescription]:
        config = resolve_config(start=project)
        checks = load_pack_checks(config=config, sources=source_vcs, engine=rule_engine)
        return describe_rules(
            config=config,
            checks=checks,
            engine=rule_engine,
            observe_phase=measure_phase,
        )

    return describe


@pytest.fixture
def open_scanner(source_vcs: SourceVcs, rule_engine: RuleEngine) -> OpenScanner:
    """Load a project's packs and open its scanner, as lint does."""

    def open_project(
        project: Path, *, user_rules: Path | None = None
    ) -> contextlib.AbstractContextManager[
        tuple[PreparedScanner | None, RuleSelection]
    ]:
        config = resolve_config(start=project)
        return open_lint_scanner(
            config=config,
            checks=load_pack_checks(
                config=config, sources=source_vcs, engine=rule_engine
            ),
            user_rules=user_rules,
            engine=rule_engine,
            observe_phase=measure_phase,
        )

    return open_project


@pytest.fixture
def user_rules(
    user_home: Path,
    _write_user_rules: None,
) -> Path:
    return user_home / ".config" / "rulepack" / "lint" / "rules"


@pytest.fixture
def outside_rule(locked_consumer: Path) -> Path:
    return locked_consumer.parent / "shared-rules" / "shared.yml"


@pytest.fixture
def _write_local_check_outside_repository(
    locked_consumer: Path, outside_rule: Path
) -> None:
    checks = locked_consumer / "lint"
    checks.mkdir()
    (checks / "sgconfig.yml").write_text(
        f"ruleDirs: ['{outside_rule.parent.as_posix()}']\n", encoding="utf-8"
    )
    outside_rule.parent.mkdir()
    outside_rule.write_text(
        "id: shared-rule\nlanguage: Python\nseverity: error\n"
        "message: Shared rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


@pytest.fixture
def _write_two_unsorted_pack_checks(source_work: Path) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-warning", "sample-error"]}
    )


@pytest.fixture
def _append_severity_override(path_consumer: Path) -> None:
    with (path_consumer / ".rulepack.toml").open("a", encoding="utf-8") as config:
        config.write('\n[pack_overrides.severity]\nsample-error = "info"\n')


@pytest.fixture
def _append_disabled_pack_check(path_consumer: Path) -> None:
    """Disable the only check the pack selects."""
    with (path_consumer / ".rulepack.toml").open("a", encoding="utf-8") as config:
        config.write('\n[pack_overrides]\ndisable = ["sample-error"]\n')


@pytest.fixture
def standalone_sgconfig(path_consumer: Path) -> Path:
    """The consumer's own sgconfig, with no packs selected."""
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace('["team/python-core"]', "[]"),
        encoding="utf-8",
    )
    checks = path_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    path = checks / "sgconfig.yml"
    path.write_text("ruleDirs: [rules]\n", encoding="utf-8")
    return path
