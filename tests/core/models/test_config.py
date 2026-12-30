from collections.abc import Callable
from pathlib import Path

from rulepack.core.models.config import (
    ConfigDescription,
    PathSource,
    ProjectConfig,
    ResolvedConfig,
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


def test_describe_config_names_the_file_when_file_is_set(
    make_config: Callable[..., ResolvedConfig], tmp_path: Path
) -> None:
    resolved = make_config(root=tmp_path, values=ProjectConfig())

    description = ConfigDescription.from_config(resolved)

    assert description.file == str(tmp_path / ".rulepack.toml")


def test_describe_config_shortens_source_paths_when_they_are_inside_the_root(
    make_config: Callable[..., ResolvedConfig], tmp_path: Path
) -> None:
    root = tmp_path / "project"
    external_source = tmp_path / "external-packs"
    resolved = make_config(
        root=root,
        values=ProjectConfig(
            sources={
                "local": PathSource(path=root / "packs" / "local"),
                "external": PathSource(path=external_source),
            },
        ),
    )

    description = ConfigDescription.from_config(resolved)

    assert description.settings["sources"] == {
        "local": {"path": "packs/local"},
        "external": {"path": str(external_source)},
    }


def test_describe_config_keeps_source_paths_absolute_when_values_are_dumped(
    make_config: Callable[..., ResolvedConfig], tmp_path: Path
) -> None:
    local = tmp_path / "packs" / "local"
    resolved = make_config(
        root=tmp_path,
        values=ProjectConfig(sources={"local": PathSource(path=local)}),
    )

    ConfigDescription.from_config(resolved)

    assert resolved.values.sources["local"].model_dump() == {"path": local}
