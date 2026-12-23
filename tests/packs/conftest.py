from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.config import PackReference
from rulepack.packs import Pack
from rulepack.sgconfig import RuleDocument


@pytest.fixture
def team_pack() -> Pack:
    return Pack(
        reference=PackReference(source="team", name="python-core"),
        checks={
            "sample-error": RuleDocument(id="sample-error", body={"id": "sample-error"})
        },
        commit=None,
    )


@pytest.fixture
def rewrite_path_config(path_consumer: Path) -> Callable[..., None]:
    def rewrite(*, old: str, new: str, append: str = "") -> None:
        config = path_consumer / ".rulepack.toml"
        config.write_text(
            config.read_text(encoding="utf-8").replace(old, new) + append,
            encoding="utf-8",
        )

    return rewrite


@pytest.fixture(params=["[]", '["team/*"]'], ids=["empty", "wildcard"])
def empty_pack_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=['disable = ["missing"]', 'severity = { missing = "warning" }'],
    ids=["disable", "severity"],
)
def unknown_check_override(request: pytest.FixtureRequest) -> str:
    return request.param
