from pathlib import Path

import pytest

from rulepack.adapters.runtime import resolve_inside
from rulepack.core.errors import ConfigError


def test_resolve_inside_returns_resolved_path_when_target_stays_within_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "source"
    root.mkdir()

    resolved = resolve_inside(
        root=root, relative=Path("lint/rules/check.yml"), field_label="rule file"
    )

    assert resolved == root.resolve() / "lint" / "rules" / "check.yml"


def test_resolve_inside_raises_config_error_when_target_escapes_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "source"
    root.mkdir()

    with pytest.raises(ConfigError, match="rule file escapes the source"):
        resolve_inside(
            root=root, relative=Path("../outside.yml"), field_label="rule file"
        )
