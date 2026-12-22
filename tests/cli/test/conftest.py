from pathlib import Path

import pytest

from tests.helpers import INVERTED_SAMPLE_ERROR_TEST


@pytest.fixture
def _invert_source_examples(source_work: Path) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )
