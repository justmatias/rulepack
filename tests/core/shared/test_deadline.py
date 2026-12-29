import math
from collections.abc import Callable

from rulepack.core.shared import apply_deadline, limit_timeout


def test_limit_timeout_keeps_the_timeout_when_no_deadline_applies() -> None:
    assert limit_timeout(60.0) == 60.0
    assert limit_timeout(None) is None


def test_limit_timeout_shortens_the_timeout_to_the_time_left_when_a_deadline_applies(
    frozen_clock: Callable[[], float],
) -> None:
    with apply_deadline(103.0, clock=frozen_clock):
        assert limit_timeout(60.0) == 3.0
        assert limit_timeout(None) == 3.0
        assert limit_timeout(1.0) == 1.0


def test_limit_timeout_returns_zero_when_the_deadline_has_passed(
    frozen_clock: Callable[[], float],
) -> None:
    with apply_deadline(99.0, clock=frozen_clock):
        assert limit_timeout(60.0) == 0.0


def test_limit_timeout_keeps_the_timeout_when_the_deadline_is_unlimited(
    frozen_clock: Callable[[], float],
) -> None:
    with apply_deadline(math.inf, clock=frozen_clock):
        assert limit_timeout(60.0) == 60.0


def test_apply_deadline_restores_no_deadline_when_the_block_ends(
    frozen_clock: Callable[[], float],
) -> None:
    with apply_deadline(103.0, clock=frozen_clock):
        assert limit_timeout(None) == 3.0

    assert limit_timeout(None) is None
