from enum import StrEnum

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer

from rulepack.config import StrictModel
from rulepack.engine import Finding
from rulepack.errors import OperationalError


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


class LintError(OperationalError):
    pass


class StepResult(StrictModel):
    """One step's outcome; its JSON lists the messages first under `findings`."""

    ok: bool
    skipped: str | None = None
    messages: list[str] = Field(
        default_factory=list, description="Diagnostics from a step that went wrong."
    )
    findings: list[Finding] = Field(
        default_factory=list, description="Check matches in the scanned code."
    )

    def has_engine_error(self) -> bool:
        return bool(self.messages) or (not self.ok and not self.findings)

    @model_serializer(mode="wrap")
    def merge_messages_into_findings(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        data = handler(self)
        messages = data.pop("messages")
        return {**data, "findings": [*messages, *data["findings"]]}
