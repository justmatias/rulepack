from pathlib import Path

import pytest

from .helpers import LAYOUT_CASES, LayoutCase


@pytest.fixture
def linked_settings(tmp_path: Path) -> Path:
    return tmp_path / "settings.json"


@pytest.fixture
def settings_target(tmp_path: Path) -> Path:
    return tmp_path / "dotfiles.json"


@pytest.fixture
def _link_settings_file(linked_settings: Path, settings_target: Path) -> None:
    settings_target.write_text("{}", encoding="utf-8")
    try:
        linked_settings.symlink_to(settings_target)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture(params=list(LAYOUT_CASES.values()), ids=list(LAYOUT_CASES))
def layout_case(request: pytest.FixtureRequest) -> LayoutCase:
    return request.param


@pytest.fixture(
    params=[
        ("rulepack hook stop", False),
        ("rulepack hook stop\n", False),
        ("rulepack hook stop 2>&1", False),
        ("rulepack hook stop &>log >|other <&0", False),
        ("rulepack hook stop --note 'a; b' \"c && d\" e\\;f", False),
        ("format && rulepack hook stop", True),
        ("rulepack hook stop || true", True),
        ("rulepack hook stop; notify", True),
        ("rulepack hook stop | tee log", True),
        ("rulepack hook stop |& tee log", True),
        ("rulepack hook stop &", True),
        ("rulepack hook stop\nnotify", True),
    ]
)
def chain_case(request: pytest.FixtureRequest) -> tuple[str, bool]:
    """A command and whether it runs more than one."""
    return request.param
