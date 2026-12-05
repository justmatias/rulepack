from typing import Protocol


class WriteRule(Protocol):
    def __call__(self, content: str, name: str = "sample.yml") -> None: ...
