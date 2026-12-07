from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from rulepack.packs.lock import write_text_atomically

EMPTY_SARIF_DOCUMENT = (
    '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ast-grep"}}, '
    '"results": []}]}\n'
)


class SarifDriver(BaseModel):
    name: str = Field(description="The tool that wrote the report.")


class SarifTool(BaseModel):
    driver: SarifDriver = Field(description="The tool's main component.")


class SarifRun(BaseModel):
    tool: SarifTool = Field(description="The tool that produced the run.")
    results: list[dict[str, Any]] = Field(
        description="The findings of one ast-grep run, as ast-grep wrote them."
    )


class SarifLog(BaseModel):
    """The parts of a native ast-grep SARIF report that decide the scan verdict."""

    version: Literal["2.1.0"] = Field(description="The SARIF version of the report.")
    runs: list[SarifRun] = Field(min_length=1, description="The tool runs.")


def write_sarif_report(path: Path, document: str) -> None:
    """Write `document` to `path` atomically, creating its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path, document)
