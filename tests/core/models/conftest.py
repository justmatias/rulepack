import pytest

from rulepack.core.models.lint import ChangedLines, Finding
from tests.conftest import FindingFactory


@pytest.fixture
def changed_lines() -> ChangedLines:
    return ChangedLines(
        untracked={"new.py"},
        ranges={"edited.py": [(10, 12)]},
    )


@pytest.fixture(
    params=[
        {"file": "new.py", "line": 5},
        {"file": "edited.py", "line": 9, "end_line": 10},
    ],
    ids=["untracked", "overlapping"],
)
def attributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)


@pytest.fixture(
    params=[
        {"file": "edited.py", "line": 1, "end_line": 5},
        {"file": "other.py", "line": 1},
    ],
    ids=["untouched-lines", "unchanged-file"],
)
def unattributable_finding(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(**request.param)
