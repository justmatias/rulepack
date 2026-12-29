from collections.abc import Callable

from rulepack.engine.outcome import JsonScanResult

type PatchJsonScan = Callable[[JsonScanResult], None]
