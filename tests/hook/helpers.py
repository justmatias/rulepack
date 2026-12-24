from pydantic import BaseModel, Field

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


class LayoutCase(BaseModel):
    like: str = Field(description="Text of the file being rewritten.")
    rendered: str = Field(description="The new document in that layout.")


LAYOUT_CASES = {
    "new": LayoutCase(like="", rendered='{\n  "a": "é"\n}\n'),
    "tabs": LayoutCase(like='{\n\t"b": 1\n}\n', rendered='{\n\t"a": "é"\n}\n'),
    "crlf": LayoutCase(
        like='{\r\n    "b": 1\r\n}\r\n', rendered='{\r\n    "a": "é"\r\n}\r\n'
    ),
    "no final newline": LayoutCase(like='{\n  "b": 1\n}', rendered='{\n  "a": "é"\n}'),
}
