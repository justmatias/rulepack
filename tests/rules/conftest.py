from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.packs import PackCheck
from rulepack.packs.catalog import discovery
from rulepack.rules import merged_sgconfig
from rulepack.sgconfig import Sgconfig
from rulepack.verify import source_packs

from .helpers import build_rule_document


@pytest.fixture
def user_rules(
    user_home: Path,
    _write_user_rules: None,  # pylint: disable=unused-argument  # the rules exist first
) -> Path:
    return user_home / ".config" / "rulepack" / "lint" / "rules"


@pytest.fixture
def invalid_rule_path(tmp_path: Path) -> Path:
    return tmp_path / "lint" / "rules" / "invalid.yml"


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


@pytest.fixture(
    params=[
        "language: Python\n",
        "- id: example\n",
        "id: 123\n",
        "id: ''\n",
        "id: false\n",
        "id: [example]\n",
        "id: sample\n---\n{}\n",
    ],
    ids=[
        "missing-id",
        "non-mapping",
        "numeric-id",
        "empty-id",
        "boolean-id",
        "list-id",
        "empty-second-document",
    ],
)
def _write_invalid_rule(
    invalid_rule_path: Path, request: pytest.FixtureRequest
) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_text(request.param, encoding="utf-8")


@pytest.fixture
def _write_non_utf8_rule(invalid_rule_path: Path) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_bytes(b"id: caf\xe9\n")


@pytest.fixture(params=["project", "pack", "pack-test", "user"])
def read_rules(
    *, request: pytest.FixtureRequest, tmp_path: Path, invalid_rule_path: Path
) -> Callable[[], object]:
    """Reads the rule folder the way one of rulepack's rule readers does."""
    rules = invalid_rule_path.parent

    def check_pack_tests() -> list[str]:
        (tmp_path / "packs.toml").touch()
        (rules.parent / "sgconfig.yml").write_text(
            "ruleDirs: []\ntestConfigs: [{testDir: rules}]\n", encoding="utf-8"
        )
        return source_packs.check_source_packs(tmp_path).messages

    readers = {
        "project": lambda: list(
            Sgconfig(rule_directories=[rules]).iter_rule_documents()
        ),
        "pack": lambda: discovery.discover_source_checks(tmp_path),
        "pack-test": check_pack_tests,
        "user": lambda: merged_sgconfig.load_user_checks(rules),
    }
    return readers[request.param]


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
