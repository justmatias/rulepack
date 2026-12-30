from pathlib import Path

import pytest

from rulepack.adapters.harnesses import FileHookSettingsReader
from rulepack.core.models.hook import CLAUDE_SETUP, UnreadableRawHookFile


@pytest.mark.parametrize("home_spelling", [".", "sub/.."], ids=["same", "other"])
def test_each_hook_file_is_read_once_when_the_project_is_the_home_directory(
    tmp_path: Path, home_spelling: str
) -> None:
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text("{}", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    reader = FileHookSettingsReader()
    home = tmp_path / home_spelling

    found = reader.discover_raw_hook_files(project=tmp_path, home=home)
    chosen, other = reader.read_raw_scopes(
        harness=CLAUDE_SETUP, user_scope=True, project=tmp_path, home=home
    )

    assert [hook_file.path for hook_file in found] == [settings]
    assert len(chosen) == 1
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
