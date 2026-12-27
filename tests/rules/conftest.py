from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.packs import PackCheck
from tests.helpers import write_source

from .helpers import build_rule_document


@pytest.fixture
def user_rules(
    user_home: Path,
    _write_user_rules: None,  # pylint: disable=unused-argument  # the rules exist first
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
def pack_checks() -> Callable[..., dict[str, PackCheck]]:
    """Builds pack checks with the given IDs, all from one source."""

    def build(*check_ids: str) -> dict[str, PackCheck]:
        return {
            check_id: PackCheck(
                pack="team/core",
                document=build_rule_document(check_id),
                commit=None,
            )
            for check_id in check_ids
        }

    return build


@pytest.fixture(
    params=[
        (set(), [], [["personal"]]),
        ({"personal"}, [], []),
        (set(), ["pack-check"], [["pack-check", "personal"]]),
        ({"pack-check"}, ["pack-check"], [["personal"]]),
    ],
    ids=["pack-wins", "project-wins", "disabled-pack-yields", "project-beats-all"],
)
def personal_rule_precedence(
    request: pytest.FixtureRequest,
) -> tuple[set[str], list[str], list[list[str]]]:
    """Loaded project IDs, disabled pack IDs, and the personal rule IDs that run."""
    return request.param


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
