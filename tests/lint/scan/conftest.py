import pytest

from rulepack.engine import Finding
from tests.conftest import FindingFactory


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(
    request: pytest.FixtureRequest, finding_factory: type[FindingFactory]
) -> Finding:
    return finding_factory.build(severity=request.param)


@pytest.fixture
def _interrupt_scan_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop the scan with Ctrl+C at the moment ast-grep would start."""

    def interrupt(*_args: object, **_arguments: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("rulepack.engine.scan.AstGrepScan._run", interrupt)
