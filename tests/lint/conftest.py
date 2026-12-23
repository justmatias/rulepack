import pytest

from rulepack.engine import Finding
from tests.conftest import FindingFactory


@pytest.fixture(params=['{"ok": true}', '{"ok": true, "findings": []}'])
def result_without_findings(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=['"oops"', '{"file": "a.py"}', "42", "null"])
def result_with_non_array_findings(request: pytest.FixtureRequest) -> str:
    return f'{{"ok": false, "findings": {request.param}}}'


@pytest.fixture
def finding_with_range_and_note(finding_factory: type[FindingFactory]) -> Finding:
    return finding_factory.build(
        column=4, end_line=12, end_column=18, note="Catch a specific exception."
    )
