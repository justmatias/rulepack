from rulepack.core.shared import collapse_text, redact_credentials, truncate_text


def test_collapse_text_replaces_non_printable_when_text_has_control_chars() -> None:
    assert collapse_text("hello\x00\t\n  world ") == "hello world"


def test_truncate_text_fills_with_dots_when_limit_leaves_no_room() -> None:
    assert truncate_text("abcdef", limit=3) == "..."
    assert truncate_text("abcdef", limit=2) == ".."


def test_redact_credentials_strips_userinfo_when_text_has_urls() -> None:
    text = "clone https://user:FAKE@TOKEN@host/repo.git: 'ssh://TOKEN@host:22/' failed"

    assert redact_credentials(text) == (
        "clone https://host/repo.git: 'ssh://host:22/' failed"
    )


def test_redact_credentials_keeps_text_when_the_at_sign_is_not_userinfo() -> None:
    text = "https://host/repo.git@v1 https://host/@scope git@host:repo.git"

    assert redact_credentials(text) == text
