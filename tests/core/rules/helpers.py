import contextlib
from collections.abc import Callable
from pathlib import Path

from rulepack.core.models.rules import RuleDescription, RuleSelection
from rulepack.core.ports import PreparedScanner

type ScanProject = Callable[..., set[tuple[str, str]]]
type DescribeProject = Callable[[Path], list[RuleDescription]]
type OpenScanner = Callable[
    ..., contextlib.AbstractContextManager[tuple[PreparedScanner | None, RuleSelection]]
]
