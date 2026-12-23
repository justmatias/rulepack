import io
import json
import sys
from pathlib import Path

import pytest

from tests.helpers import INVERTED_SAMPLE_ERROR_TEST


@pytest.fixture
def _invert_source_examples(source_work: Path) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )


@pytest.fixture
def _feed_post_edit_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps({"tool_input": {"file_path": "target.py"}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
