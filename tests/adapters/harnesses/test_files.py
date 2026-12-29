from pathlib import Path

import pytest

from rulepack.adapters.harnesses import FileHookSettingsReader
from rulepack.core.models.hook import CLAUDE_SETUP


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
