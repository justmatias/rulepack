from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["error", "warning", "info", "hint"]
SEVERITY_ORDER: tuple[Severity, ...] = get_args(Severity)
CommitHash = Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BoundaryModel(BaseModel):
    pass
