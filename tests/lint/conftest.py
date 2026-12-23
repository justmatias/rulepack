import pytest

from rulepack.engine import Finding
from tests.conftest import FindingFactory


@pytest.fixture
def finding_with_range_and_note(finding_factory: type[FindingFactory]) -> Finding:
    return finding_factory.build(
        column=4, end_line=12, end_column=18, note="Catch a specific exception."
    )
