import logging
import sys
import time

from rulepack.config import Severity
from rulepack.hook import HookEvent, run_hook_event

logger = logging.getLogger(__name__)


def deliver_hook_event(*, event: HookEvent, min_severity: Severity | None) -> int:
    """Run one hook call on stdin's payload; the exit code the agent expects."""
    # Harnesses show the hook's stderr to the agent, so keep lint's info logs out.
    logging.getLogger("rulepack").setLevel(logging.WARNING)
    started = time.monotonic()
    try:
        payload_text = sys.stdin.read()
    except (OSError, ValueError) as error:
        logger.warning("rulepack hook: scan incomplete: %s", error)
        return 0
    result = run_hook_event(
        payload_text=payload_text,
        event=event,
        min_severity=min_severity,
        started=started,
    )
    for warning in result.warnings:
        logger.warning("%s", warning)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    return result.exit_code
