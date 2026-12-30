from collections.abc import Callable
from pathlib import Path

import pytest

from tests.helpers.integration import PROJECT_STORE


@pytest.mark.parametrize("prefix", ["", "\ufeff"], ids=["utf8", "utf8-bom"])
def test_update_config_refs_keeps_comments_when_moving_a_ref(
    *, prefix: str, git_repository: Path, write_config: Callable[..., Path]
) -> None:
    source = (
        "# keep this comment\n"
        '[sources.team]\ngit = "https://example.invalid/team.git"\n'
    )
    config_file = write_config(f'{prefix}{source}ref = "v1.0.0"  # pinned\n')
    assert 'ref = "v1.0.0"' in config_file.read_text(encoding="utf-8")

    PROJECT_STORE.update_config_refs(
        config=PROJECT_STORE.resolve_config(start=git_repository),
        refs={"team": "v1.1.0"},
    )

    assert config_file.read_text(encoding="utf-8") == (
        f'{prefix}{source}ref = "v1.1.0"  # pinned\n'
    )


@pytest.mark.parametrize(
    "local_checks", [False, True], ids=["no-local-checks", "local-checks"]
)
def test_init_project_writes_nothing_when_config_is_a_dangling_symlink(
    *,
    local_checks: bool,
    git_repository: Path,
    outside_target: Path,
    link_to_outside: Callable[[str], Path],
) -> None:
    link = link_to_outside(".rulepack.toml")
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()

    created = PROJECT_STORE.init_project(root=git_repository, local_checks=local_checks)

    assert not created
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()
    assert not (git_repository / "lint").exists()


def test_init_project_skips_the_placeholder_when_it_is_a_dangling_symlink(
    *,
    git_repository: Path,
    outside_target: Path,
    link_to_outside: Callable[[str], Path],
) -> None:
    link = link_to_outside("lint/rules/.gitkeep")
    config = git_repository / ".rulepack.toml"
    assert link.is_symlink() and not link.exists()
    assert not config.exists()

    created = PROJECT_STORE.init_project(root=git_repository, local_checks=True)

    assert created == [config]
    assert link.is_symlink() and not link.exists()
    assert not outside_target.exists()
