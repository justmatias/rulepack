from rulepack.engine.outcome import EngineError, ScanOutcome

from .models import StepResult


def judge_scan(outcome: ScanOutcome) -> StepResult:
    """Fail on an engine error or on any finding, at every severity."""
    if isinstance(outcome, EngineError):
        return StepResult(ok=False, findings=[*outcome.messages])
    return StepResult(ok=not outcome, findings=[*outcome])
