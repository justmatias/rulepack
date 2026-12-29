from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers import make_git_repository, write_config_file


@pytest.fixture(scope="session")
def property_git_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_git_repository(
        tmp_path_factory.mktemp("property-config") / "repository"
    )


@pytest.fixture(scope="session")
def property_write_config(property_git_repository: Path) -> Callable[[str], Path]:
    def write(content: str) -> Path:
        return write_config_file(repository=property_git_repository, content=content)

    return write


@pytest.fixture(
    params=[
        'git = "https://example.invalid/team.git"\nref = "main"\npath = "team"\n',
        "",
        'git = "--no-such-flag-probe"\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = "--no-such-flag-probe"\n',
        'git = "https://example.invalid/team.git"\n',
        'path = "team"\nref = "main"\n',
        'git = ""\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = ""\n',
    ],
    ids=[
        "git-and-path",
        "neither",
        "option-url",
        "option-ref",
        "git-without-ref",
        "path-with-ref",
        "empty-url",
        "empty-ref",
    ],
)
def invalid_source(request: pytest.FixtureRequest) -> str:
    return f"[sources.team]\n{request.param}"


@pytest.fixture
def _hide_git_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report every `.git` as missing: the temporary folder may sit in a checkout."""
    exists = Path.exists

    def exists_unless_git(path: Path) -> bool:
        return path.name != ".git" and exists(path)

    monkeypatch.setattr(Path, "exists", exists_unless_git)
