from rulepack.engine import Finding
from rulepack.hook import ProjectScan
from rulepack.hook.format import STOP_CHAR_BUDGET, FindingsFormatter, FindingsReport
from rulepack.lint import StepResult

RETRIEVAL_COMMAND = "rulepack lint --json"


def render_findings(
    *,
    findings: list[Finding] | None = None,
    messages: list[str] | None = None,
    budget: int = STOP_CHAR_BUDGET,
    command: str = RETRIEVAL_COMMAND,
) -> FindingsReport:
    scan = StepResult(ok=False, findings=findings or [], messages=messages or [])
    return FindingsFormatter(
        char_budget=budget,
        retrieval_command=command,
    ).format([ProjectScan(scan=scan)])
