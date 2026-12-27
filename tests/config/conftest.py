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
        pytest.param(('rule_dir = "rules"\n', "rule_dir"), id="top-level"),
        pytest.param(
            ('[scan]\nexcludes = ["generated/**"]\n', "scan.excludes"), id="nested"
        ),
        pytest.param(("bogus = 1\n", "bogus"), id="bogus"),
    ]
)
def unknown_key_case(request: pytest.FixtureRequest) -> tuple[str, str]:
    """A config with an unknown key and the field name the error must report."""
    return request.param


@pytest.fixture(
    params=[
        'git = "https://example.invalid/team.git"\nref = "main"\npath = "team"\n',
        "",
        'git = "--no-such-flag-probe"\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = "--no-such-flag-probe"\n',
        'git = "https://example.invalid/team.git"\n',
        'path = "team"\nref = "main"\n',
    ],
    ids=[
        "git-and-path",
        "neither",
        "option-url",
        "option-ref",
        "git-without-ref",
        "path-with-ref",
    ],
)
def invalid_source(request: pytest.FixtureRequest) -> str:
    return f"[sources.team]\n{request.param}"
