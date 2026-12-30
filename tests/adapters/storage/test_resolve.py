from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.core.errors import ConfigError
from rulepack.core.models.config import PathSource
from tests.helpers.integration import PROJECT_STORE


def test_config_uses_defaults_when_file_is_missing(git_repository: Path) -> None:
    config = PROJECT_STORE.resolve_config(start=git_repository)

    assert config.file is None
    assert config.root == git_repository
    assert config.checks_dir == git_repository / "lint"


def test_pyproject_table_is_ignored_when_no_rulepack_toml(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config(
        '[tool.rulepack]\nsgconfig = "checks/sgconfig.yml"\n', name="pyproject.toml"
    )

    assert PROJECT_STORE.resolve_config(start=git_repository).file is None


@pytest.mark.parametrize(
    ("config_text", "unknown_field"),
    [
        pytest.param('rule_dir = "rules"\n', "rule_dir", id="top-level"),
        pytest.param(
            '[scan]\nexcludes = ["generated/**"]\n', "scan.excludes", id="nested"
        ),
        pytest.param("bogus = 1\n", "bogus", id="bogus"),
    ],
)
def test_config_error_names_the_file_and_field_when_a_key_is_unknown(
    *,
    git_repository: Path,
    write_config: Callable[..., Path],
    config_text: str,
    unknown_field: str,
) -> None:
    config_file = write_config(config_text)

    with pytest.raises(ConfigError) as error_info:
        PROJECT_STORE.resolve_config(start=git_repository)

    assert str(error_info.value) == (
        f"{config_file}: {unknown_field}: Extra inputs are not permitted"
    )


def test_config_fails_when_source_lint_require_examples_is_set(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config("[source_lint]\nrequire_examples = true\n")

    with pytest.raises(
        ConfigError,
        match=(
            r"`\[source_lint\]\.require_examples` was removed; "
            r"`packs validate` always requires examples\."
        ),
    ):
        PROJECT_STORE.resolve_config(start=git_repository)


@pytest.mark.usefixtures("_write_scan_exclude_config")
def test_config_is_found_when_started_from_a_subfolder(git_repository: Path) -> None:
    subfolder = git_repository / "package" / "module"
    subfolder.mkdir(parents=True)

    config = PROJECT_STORE.resolve_config(start=subfolder)

    assert config.file == git_repository / ".rulepack.toml"
    assert config.checks_dir == git_repository / "lint"


def test_config_is_not_found_when_it_is_above_the_git_root(
    git_repository: Path,
) -> None:
    (git_repository.parent / ".rulepack.toml").write_text(
        '[scan]\nexclude = ["outside/**"]\n'
    )

    config = PROJECT_STORE.resolve_config(start=git_repository)

    assert config.file is None
    assert config.values.scan.exclude == []


@pytest.mark.usefixtures("_write_path_source_config")
def test_config_resolves_a_path_source_against_the_config_when_started_below_it(
    git_repository: Path,
) -> None:

    config = PROJECT_STORE.resolve_config(start=git_repository / "packs")

    assert config.values.sources["team"] == PathSource(
        path=git_repository / "packs/team"
    )


def test_config_expands_the_home_folder_when_a_path_source_starts_with_a_tilde(
    *, git_repository: Path, write_config: Callable[..., Path], user_home: Path
) -> None:
    write_config('[sources.team]\npath = "~/packs"\n')

    config = PROJECT_STORE.resolve_config(start=git_repository)

    assert config.values.sources["team"] == PathSource(path=user_home / "packs")


def test_config_fails_when_a_source_is_not_one_git_ref_or_one_path(
    *, git_repository: Path, write_config: Callable[..., Path], invalid_source: str
) -> None:
    write_config(invalid_source)

    with pytest.raises(ConfigError, match=r"sources\.team"):
        PROJECT_STORE.resolve_config(start=git_repository)


def test_config_fails_when_a_pack_table_names_more_than_one_pack(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('packs = [{source = "team", name = "core/extra"}]\n')

    with pytest.raises(ConfigError, match=r"packs\.0"):
        PROJECT_STORE.resolve_config(start=git_repository)


@pytest.mark.parametrize(
    "pack",
    [
        pytest.param("python-core", id="no-source"),
        pytest.param("/python-core", id="no-name"),
    ],
)
def test_config_fails_when_a_pack_name_has_no_source(
    *, git_repository: Path, write_config: Callable[..., Path], pack: str
) -> None:
    config_file = write_config(f'packs = ["{pack}"]\n')

    with pytest.raises(ConfigError) as error:
        PROJECT_STORE.resolve_config(start=git_repository)

    assert str(error.value) == (
        f"{config_file}: packs.0: Value error, pack {pack!r}: "
        "select packs as '<source>/<pack>'"
    )


def test_config_fails_when_a_source_name_has_a_slash(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('[sources."a/b"]\npath = "packs/a"\n')

    with pytest.raises(ConfigError, match=r"sources\.'a/b'"):
        PROJECT_STORE.resolve_config(start=git_repository)


def test_config_reads_scan_settings_when_file_starts_with_a_utf8_bom(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('\ufeff[scan]\nexclude = ["generated/**"]\n')

    assert PROJECT_STORE.resolve_config(start=git_repository).values.scan.exclude == [
        "generated/**"
    ]


def test_config_fails_when_the_file_is_not_valid_toml(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config("packs = \n")

    with pytest.raises(ConfigError, match="invalid TOML"):
        PROJECT_STORE.resolve_config(start=git_repository)


def test_config_fails_when_the_file_is_not_utf8(git_repository: Path) -> None:
    config_file = git_repository / ".rulepack.toml"
    invalid = b"\xff"
    config_file.write_bytes(invalid)

    with pytest.raises(ConfigError) as error:
        PROJECT_STORE.resolve_config(start=git_repository)

    assert str(error.value) == f"{config_file}: expected UTF-8 encoded TOML"
    assert config_file.read_bytes() == invalid


def test_config_fails_when_a_field_has_the_wrong_type(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    config_file = write_config("packs = 1\n")

    with pytest.raises(ConfigError) as error:
        PROJECT_STORE.resolve_config(start=git_repository)

    assert str(error.value) == f"{config_file}: packs: Input should be a valid list"


def test_config_reads_non_ascii_text_when_the_file_is_utf8(
    git_repository: Path, write_config: Callable[..., Path]
) -> None:
    write_config('[scan]\nexclude = ["café/**"]\n')

    assert PROJECT_STORE.resolve_config(start=git_repository).values.scan.exclude == [
        "café/**"
    ]
