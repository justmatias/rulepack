from pathlib import Path

import pytest

from rulepack.hook.setup.settings_file import render_settings, write_settings_file

from .helpers import LayoutCase


def test_render_keeps_the_old_layout_when_rewriting(layout_case: LayoutCase) -> None:
    rendered = render_settings(document={"a": "\u00e9"}, like=layout_case.like)

    assert rendered == layout_case.rendered


def test_write_keeps_line_endings_when_text_has_crlf(tmp_path: Path) -> None:
    path = tmp_path / "new" / "settings.json"
    assert not path.parent.exists()

    write_settings_file(path=path, text="{\r\n}\r\n")

    assert path.read_bytes() == b"{\r\n}\r\n"


@pytest.mark.usefixtures("_link_settings_file")
def test_write_updates_the_target_when_path_is_a_symlink(
    *, linked_settings: Path, settings_target: Path
) -> None:
    assert linked_settings.is_symlink()
    assert settings_target.read_text(encoding="utf-8") == "{}"

    write_settings_file(path=linked_settings, text='{"a": 1}')

    assert linked_settings.is_symlink()
    assert settings_target.read_text(encoding="utf-8") == '{"a": 1}'
