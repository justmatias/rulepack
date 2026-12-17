from enum import StrEnum

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from rulepack.config import StrictModel
from rulepack.engine import Finding
from rulepack.errors import OperationalError


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"
    JSON_DETAILS = "json-details"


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

    @model_validator(mode="before")
    @classmethod
    def split_messages_from_findings(cls, data: object) -> object:
        if not isinstance(data, dict) or "messages" in data:
            return data
        entries = data.get("findings", [])
        if not isinstance(entries, list):
            return data
        return {
            **data,
            "messages": [entry for entry in entries if isinstance(entry, str)],
            "findings": [entry for entry in entries if not isinstance(entry, str)],
        }

    @model_serializer(mode="wrap")
    def merge_messages_into_findings(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        data = handler(self)
        messages = data.pop("messages")
        return {**data, "findings": [*messages, *data["findings"]]}
