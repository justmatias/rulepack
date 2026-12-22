from rulepack.utils import collapse_text, truncate_text


def test_collapse_text_replaces_non_printable_when_text_has_control_chars() -> None:
    assert collapse_text("hello\x00\t\n  world ") == "hello world"


def test_truncate_text_fills_with_dots_when_limit_leaves_no_room() -> None:
    assert truncate_text("abcdef", limit=3) == "..."
    assert truncate_text("abcdef", limit=2) == ".."
