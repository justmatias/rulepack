from pathlib import Path

import pytest

from rulepack.adapters.harnesses import FileHookSettingsReader
from rulepack.core.models.hook import CLAUDE_SETUP, RawHookFile, UnreadableRawHookFile


@pytest.mark.parametrize("home_spelling", [".", "sub/.."], ids=["same", "other"])
def test_discover_raw_hook_files_reads_each_file_once_when_project_is_home(
    tmp_path: Path, home_spelling: str
) -> None:
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    reader = FileHookSettingsReader()
    home = tmp_path / home_spelling

    found = reader.discover_raw_hook_files(project=tmp_path, home=home)

    assert [hook_file.path for hook_file in found] == [settings]
    assert isinstance(found[0], RawHookFile)
    assert found[0].content == b"{}"


@pytest.mark.parametrize("home_spelling", [".", "sub/.."], ids=["same", "other"])
def test_read_raw_scopes_lists_only_the_other_scope_when_project_is_home(
    tmp_path: Path, home_spelling: str
) -> None:
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    reader = FileHookSettingsReader()
    home = tmp_path / home_spelling

    chosen, other = reader.read_raw_scopes(
        harness=CLAUDE_SETUP, user_scope=True, project=tmp_path, home=home
    )

    assert [hook_file.path.resolve() for hook_file in chosen] == [settings]
    assert isinstance(chosen[0], RawHookFile)
    assert chosen[0].content == b"{}"
    assert [hook_file.path.name for hook_file in other] == ["settings.local.json"]


def test_read_raw_scopes_returns_unreadable_when_hook_path_is_a_directory(
    tmp_path: Path,
) -> None:
    directory = tmp_path / ".claude" / "settings.local.json"
    directory.mkdir(parents=True)
    reader = FileHookSettingsReader()

    chosen, _ = reader.read_raw_scopes(
        harness=CLAUDE_SETUP,
        user_scope=False,
        project=tmp_path,
        home=tmp_path / "home",
    )

    assert isinstance(chosen[1], UnreadableRawHookFile)
    assert chosen[1].path == directory
    assert isinstance(chosen[1].error, OSError)
