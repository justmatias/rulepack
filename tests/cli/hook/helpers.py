from pydantic import BaseModel, ConfigDict

QUIET = (0, "", "")

type HarnessPayloads = tuple[dict[str, object], dict[str, object], dict[str, object]]


class AntigravityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overwriteResult: str | None = None
    decision: str | None = None
    reason: str | None = None
