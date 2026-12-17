from collections.abc import Callable
from pathlib import Path

from rulepack.config import (
    ConfigDescription,
    SettingDescription,
    describe_config,
    resolve_config,
)


def test_describe_config_reports_defaults_when_no_config_file_exists(
    git_repository: Path,
) -> None:
    resolved = resolve_config(start=git_repository)

    description = describe_config(resolved)

    assert isinstance(description, ConfigDescription)
    assert description.file is None
    assert description.root == str(git_repository)
    assert description.settings["checks_dir"] == SettingDescription(
        value="lint", source="default"
    )
    assert description.settings["scan.exclude"] == SettingDescription(
        value=[], source="default"
    )


def test_describe_config_formats_paths_and_origins_when_file_and_flag_are_set(
    *,
    git_repository: Path,
    tmp_path: Path,
    write_config: Callable[..., Path],
) -> None:
    external_source = tmp_path / "external-packs"
    external_source.mkdir()
    config_file = write_config(
        f'checks_dir = "checks"\n'
        f'[fixtures]\ninvalid = ["bad"]\n'
        f'[sources.local]\npath = "packs/local"\n'
        f'[sources.external]\npath = "{external_source.as_posix()}"\n'
    )
    resolved = resolve_config(
        start=git_repository, checks_dir=git_repository / "override"
    )

    description = describe_config(resolved)

    assert description.file == str(config_file)
    assert description.settings["checks_dir"] == SettingDescription(
        value="override", source="flag"
    )
    assert description.settings["fixtures.invalid"] == SettingDescription(
        value=["bad"], source="file"
    )
    assert description.settings["sources"] == SettingDescription(
        value={
            "local": {"path": "packs/local"},
            "external": {"path": str(external_source)},
        },
        source="file",
    )
