from collections.abc import Callable
from pathlib import Path

from rulepack.core.models.config import ConfigDescription
from tests.helpers.integration import PROJECT_STORE


def test_describe_config_reports_defaults_when_no_config_file_exists(
    git_repository: Path,
) -> None:
    resolved = PROJECT_STORE.resolve_config(start=git_repository)

    description = ConfigDescription.from_config(resolved)

    assert isinstance(description, ConfigDescription)
    assert description.file is None
    assert description.root == str(git_repository)
    assert description.settings["scan.exclude"] == []


def test_describe_config_formats_paths_when_file_is_set(
    *,
    git_repository: Path,
    tmp_path: Path,
    write_config: Callable[..., Path],
) -> None:
    external_source = tmp_path / "external-packs"
    external_source.mkdir()
    config_file = write_config(
        f'[scan]\nexclude = ["bad"]\n'
        f'[sources.local]\npath = "packs/local"\n'
        f'[sources.external]\npath = "{external_source.as_posix()}"\n'
    )
    resolved = PROJECT_STORE.resolve_config(start=git_repository)

    description = ConfigDescription.from_config(resolved)

    assert description.file == str(config_file)
    assert description.settings["scan.exclude"] == ["bad"]
    assert description.settings["sources"] == {
        "local": {"path": "packs/local"},
        "external": {"path": str(external_source)},
    }
    # Only the description shortens paths; a plain dump keeps them absolute.
    assert resolved.values.sources["local"].model_dump() == {
        "path": git_repository / "packs" / "local"
    }
