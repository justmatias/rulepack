from pathlib import Path

from rulepack.adapters.harnesses import write_settings_file
from tests.helpers.integration import symlink_or_skip


def test_write_keeps_line_endings_when_text_has_crlf(tmp_path: Path) -> None:
    path = tmp_path / "new" / "settings.json"
    assert not path.parent.exists()

    write_settings_file(path=path, text="{\r\n}\r\n")

    assert path.read_bytes() == b"{\r\n}\r\n"


def test_write_keeps_the_link_when_the_settings_file_is_a_symlink(
    tmp_path: Path,
) -> None:
    target = tmp_path / "dotfiles.json"
    target.write_text("old", encoding="utf-8")
    link = tmp_path / "settings.json"
    symlink_or_skip(link=link, target=target)
    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "old"

    write_settings_file(path=link, text="new")

    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "new"
