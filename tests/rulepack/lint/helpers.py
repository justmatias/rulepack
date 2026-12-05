from typing import Protocol


class RunLint(Protocol):
    def __call__(self, *arguments: str) -> tuple[int, dict]: ...
