from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["error", "warning", "info", "hint"]
SEVERITY_ORDER: tuple[Severity, ...] = get_args(Severity)
CommitHash = Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]


class StrictModel(BaseModel):
    """A model that rulepack builds itself, so an unknown field is a mistake."""

    model_config = ConfigDict(extra="forbid")


class BoundaryModel(BaseModel):
    """A model that parses outside input, so it tolerates unknown fields.

    Use it for agent payloads, hook files, ast-grep output, YAML, environment
    settings and saved session state.
    """
