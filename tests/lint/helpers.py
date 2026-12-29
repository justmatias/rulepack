from collections.abc import Callable

from rulepack.core.models.lint import JsonScanResult

type PatchJsonScan = Callable[[JsonScanResult], None]
