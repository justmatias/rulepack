from pathlib import Path

from rulepack.hook.attribution import omit_preexisting_findings
from rulepack.lint import StepResult
from rulepack.utils import apply_deadline
from tests.conftest import FindingFactory


def test_omit_preexisting_findings_keeps_every_finding_when_git_cannot_answer(
    *,
    git_failure_deadline: float,
    finding_factory: type[FindingFactory],
    tmp_path: Path,
) -> None:
    scan = StepResult(ok=False, findings=[finding_factory.build(file="a.py")])

    with apply_deadline(git_failure_deadline, clock=lambda: 1):
        kept = omit_preexisting_findings(scan=scan, root=tmp_path, files={"a.py"})

    assert kept == scan
