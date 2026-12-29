from collections.abc import Callable

from rulepack.core.models.lint import JsonScanResult
from rulepack.core.ports import RuleEngine

type BuildJsonEngine = Callable[[JsonScanResult], RuleEngine]
