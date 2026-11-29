from pathlib import Path

import pytest

SAMPLE_REPOSITORY = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def sample_repository() -> Path:
    return SAMPLE_REPOSITORY
