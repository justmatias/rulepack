from pathlib import Path

from rulepack.hook.settings_file import render_settings, write_settings_file

from .helpers import LayoutCase


def test_render_keeps_the_old_layout_when_rewriting(layout_case: LayoutCase) -> None:
    rendered = render_settings(document={"a": "\u00e9"}, like=layout_case.like)

    assert rendered == layout_case.rendered


def test_write_keeps_line_endings_when_text_has_crlf(tmp_path: Path) -> None:
    path = tmp_path / "new" / "settings.json"
    assert not path.parent.exists()

    write_settings_file(path=path, text="{\r\n}\r\n")

    assert path.read_bytes() == b"{\r\n}\r\n"
