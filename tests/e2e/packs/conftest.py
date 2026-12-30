from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest

from tests.e2e.helpers import CliProject, RunCommand
from tests.helpers.integration import redirect_git_url

from .helpers import CREDENTIAL_URL, PackProject, PackSource, UnbuildablePack


@pytest.fixture
def pack_source(source_work: Path, source_url: str) -> PackSource:
    return PackSource(
        work=source_work,
        bare=source_work.with_suffix(".git"),
        url=source_url,
    )


@pytest.fixture
def source_project(source_work: Path, run_rulepack: RunCommand) -> CliProject:
    return CliProject(root=source_work, run_rulepack=run_rulepack)


@pytest.fixture
def pack_consumer_project(consumer: Path, run_rulepack: RunCommand) -> PackProject:
    return PackProject(root=consumer, run_rulepack=run_rulepack)


@pytest.fixture
def locked_pack_project(locked_consumer: Path, run_rulepack: RunCommand) -> PackProject:
    return PackProject(root=locked_consumer, run_rulepack=run_rulepack)


@pytest.fixture
def drifted_config_commit(
    pack_consumer_project: PackProject, pack_source: PackSource
) -> str:
    locked = pack_source.publish_tags("v1.0.0", "v2.0.0")["v2.0.0"]
    pack_consumer_project.lock_at_ref("v2.0.0")
    assert pack_consumer_project.read_pin()["commit"] == locked
    pack_consumer_project.replace_text(
        relative=".rulepack.toml", old='ref = "v2.0.0"', new='ref = "v1.0.0"'
    )
    return locked


@pytest.fixture(params=[["upgrade"], ["upgrade", "--dry-run"]], ids=" ".join)
def pin_moving_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def read_text_spy() -> MagicMock:
    return create_autospec(Path.read_text, side_effect=Path.read_text)


@pytest.fixture
def _install_read_text_spy(
    read_text_spy: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "read_text", read_text_spy)


@pytest.fixture(params=[".rulepack.toml", "rulepack.lock", "packs.toml"])
def toml_input(
    *, request: pytest.FixtureRequest, path_consumer: Path, source_work: Path
) -> Path:
    root = source_work if request.param == "packs.toml" else path_consumer
    return root / request.param


@pytest.fixture
def toml_field(toml_input: Path) -> str:
    return {
        ".rulepack.toml": "packs",
        "rulepack.lock": "sources",
        "packs.toml": "private",
    }[toml_input.name]


@pytest.fixture
def _redirect_credential_url(source_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    redirect_git_url(
        monkeypatch=monkeypatch, url=source_url, replacement=CREDENTIAL_URL
    )


@pytest.fixture
def unbuildable_pack() -> UnbuildablePack:
    return UnbuildablePack(
        manifest='[packs.renamed]\nchecks = ["sample-error"]\n',
        error="source 'team' has no pack 'python-core'",
    )
