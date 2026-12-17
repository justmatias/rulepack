from rulepack.engine import EngineError, ScanOutcome
from rulepack.lint.models import StepResult


def judge_scan(outcome: ScanOutcome) -> StepResult:
    """Fail on an engine error or on any finding, at every severity."""
    if isinstance(outcome, EngineError):
        return StepResult(ok=False, messages=outcome.messages)
    return StepResult(ok=not outcome, findings=outcome)
