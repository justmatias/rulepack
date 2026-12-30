from collections.abc import Callable
from pathlib import Path

from rulepack.core.models.config import (
    ConfigDescription,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
    ScanSettings,
)


def test_describe_config_reports_defaults_when_no_config_file_exists(
    make_config: Callable[..., ResolvedConfig],
    tmp_path: Path,
) -> None:
    resolved = make_config(root=tmp_path, file=None)

    description = ConfigDescription.from_config(resolved)

    assert description.file is None
    assert description.root == str(tmp_path)
    assert description.settings["scan.exclude"] == []


def test_describe_config_formats_paths_when_file_is_set(
    make_config: Callable[..., ResolvedConfig],
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    external_source = tmp_path / "external-packs"
    external_source.mkdir()
    config_file = root / ".rulepack.toml"
    resolved = make_config(
        root=root,
        values=ProjectConfig(
            scan=ScanSettings(exclude=["bad"]),
            sources={
                "local": PathSource(path=root / "packs" / "local"),
                "external": PathSource(path=external_source),
            },
        ),
    )

    description = ConfigDescription.from_config(resolved)

    assert description.file == str(config_file)
    assert description.settings["scan.exclude"] == ["bad"]
    assert description.settings["sources"] == {
        "local": {"path": "packs/local"},
        "external": {"path": str(external_source)},
    }
    # Only the description shortens paths; a plain dump keeps them absolute.
    assert resolved.values.sources["local"].model_dump() == {
        "path": root / "packs" / "local"
    }
