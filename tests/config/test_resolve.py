from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import tomlkit
from hypothesis import HealthCheck, given, settings

from rulepack.config import ConfigError, PathSource, ProjectConfig, resolve_config

from .helpers import PROJECT_CONFIGS


def test_config_uses_defaults_when_file_is_missing(git_repository: Path) -> None:
    config = resolve_config(start=git_repository)

    assert config.file is None
    assert config.root == git_repository
    assert config.values.checks_dir == git_repository / "lint"
    assert set(config.sources.values()) == {"default"}


def test_config_reads_rulepack_toml_when_it_exists(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('checks_dir = "checks"\n[scan]\nexclude = ["generated/**"]\n')

    config = resolve_config(start=git_repository)

    assert config.values.checks_dir == git_repository / "checks"
    assert config.values.scan.exclude == ["generated/**"]
    assert config.sources["checks_dir"] == "file"
    assert config.sources["scan.exclude"] == "file"
    assert config.sources["scan.extensions"] == "default"


def test_invalid_fixtures_resolve_against_config_file_when_they_are_relative(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    (git_repository / "sub").mkdir()
    write_config('[fixtures]\ninvalid = ["fixtures/invalid"]\n', "sub/.rulepack.toml")

    config = resolve_config(start=git_repository / "sub")

    assert config.values.fixtures.invalid == [git_repository / "sub/fixtures/invalid"]


def test_pyproject_table_is_ignored_when_no_rulepack_toml(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config(
        '[tool.rulepack]\nsgconfig = "checks/sgconfig.yml"\n', name="pyproject.toml"
    )

    assert resolve_config(start=git_repository).file is None


def test_config_fails_when_key_is_unknown(
    *, git_repository: Path, write_config: Callable[..., Path], unknown_key_config: str
) -> None:
    write_config(unknown_key_config)

    with pytest.raises(ConfigError, match="Extra inputs are not permitted"):
        resolve_config(start=git_repository)


@pytest.mark.usefixtures("_write_checks_dir_config", "_change_to_git_repository")
def test_checks_dir_comes_from_flag_when_file_also_sets_it(
    git_repository: Path,
) -> None:
    config = resolve_config(checks_dir=Path("other"))

    assert config.values.checks_dir == git_repository / "other"
    assert config.sources["checks_dir"] == "flag"


def test_checks_dir_uses_home_when_flag_starts_with_tilde(git_repository: Path) -> None:
    config = resolve_config(checks_dir=Path("~/checks"), start=git_repository)

    assert config.values.checks_dir == Path.home() / "checks"


@pytest.mark.usefixtures("_write_checks_dir_config")
def test_config_is_found_when_started_from_a_subfolder(git_repository: Path) -> None:
    subfolder = git_repository / "package" / "module"
    subfolder.mkdir(parents=True)

    config = resolve_config(start=subfolder)

    assert config.file == git_repository / ".rulepack.toml"
    assert config.values.checks_dir == git_repository / "checks"


def test_config_is_not_found_when_it_is_above_the_git_root(
    git_repository: Path,
) -> None:
    (git_repository.parent / ".rulepack.toml").write_text('checks_dir = "outside"\n')

    config = resolve_config(start=git_repository)

    assert config.file is None
    assert config.values.checks_dir == git_repository / "lint"


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_resolves_a_path_source_against_the_config_when_started_below_it(
    git_repository: Path,
) -> None:

    config = resolve_config(start=git_repository / "packs")

    assert config.values.sources["team"] == PathSource(
        path=git_repository / "packs/team"
    )


def test_config_fails_when_a_source_is_not_one_git_ref_or_one_path(
    *, git_repository: Path, write_config: Callable[..., Path], invalid_source: str
) -> None:
    write_config(invalid_source)

    with pytest.raises(ConfigError, match=r"sources\.team"):
        resolve_config(start=git_repository)


def test_config_fails_when_a_pack_table_names_more_than_one_pack(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('packs = [{source = "team", name = "core/extra"}]\n')

    with pytest.raises(ConfigError, match=r"packs\.0"):
        resolve_config(start=git_repository)


def test_config_fails_when_the_file_is_not_valid_toml(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config("checks_dir = \n")

    with pytest.raises(ConfigError, match="invalid TOML"):
        resolve_config(start=git_repository)


# Each example rewrites the same config file, so sharing the repository is safe.
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(file_values=PROJECT_CONFIGS)
def test_config_values_equal_the_validated_file_when_its_paths_are_absolute(
    *,
    git_repository: Path,
    write_config: Callable[..., Path],
    file_values: dict[str, Any],
) -> None:
    write_config(tomlkit.dumps(file_values))

    config = resolve_config(start=git_repository)

    assert config.values == ProjectConfig.model_validate(file_values)
