from pathlib import Path

from rulepack.core.models.lint import ChangedLines, Finding


def test_changes_touch_finding_when_untracked_or_overlapping_changes(
    *, changed_lines: ChangedLines, attributable_finding: Finding, tmp_path: Path
) -> None:
    assert changed_lines.touches(attributable_finding, root=tmp_path)


def test_changes_do_not_touch_finding_when_outside_changes(
    *, changed_lines: ChangedLines, unattributable_finding: Finding, tmp_path: Path
) -> None:
    assert not changed_lines.touches(unattributable_finding, root=tmp_path)
