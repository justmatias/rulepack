from pathlib import Path

from rulepack.hook.changes import remove_hooks, render_settings, write_settings_file
from rulepack.hook.harnesses.setup import ANTIGRAVITY_SETUP

from .helpers import LayoutCase


def test_render_keeps_the_old_layout_when_rewriting(layout_case: LayoutCase) -> None:
    rendered = render_settings(document={"a": "\u00e9"}, like=layout_case.like)

    assert rendered == layout_case.rendered


def test_write_keeps_line_endings_when_text_has_crlf(tmp_path: Path) -> None:
    path = tmp_path / "new" / "settings.json"
    assert not path.parent.exists()

    write_settings_file(path=path, text="{\r\n}\r\n")

    assert path.read_bytes() == b"{\r\n}\r\n"


def test_remove_hooks_drops_the_hook_set_when_removal_empties_it() -> None:
    handler = {"type": "command", "command": "rulepack hook stop"}
    document: dict[str, object] = {
        "empty": {},
        "rulepack": {"Stop": [handler]},
        "format": {"Stop": [{"command": "fmt"}, handler]},
    }

    stripped = remove_hooks(harness=ANTIGRAVITY_SETUP, document=document)

    assert stripped == {"empty": {}, "format": {"Stop": [{"command": "fmt"}]}}
    assert list(document) == ["empty", "rulepack", "format"]


def test_remove_hooks_preserves_metadata_when_named_set_file_has_non_table_keys() -> (
    None
):
    document: dict[str, object] = {
        "version": 1,
        "rulepack": {"Stop": [{"type": "command", "command": "rulepack hook stop"}]},
    }

    stripped = remove_hooks(harness=ANTIGRAVITY_SETUP, document=document)

    assert stripped == {"version": 1}
    assert list(document) == ["version", "rulepack"]
