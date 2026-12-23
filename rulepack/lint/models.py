from pydantic import Field, SerializerFunctionWrapHandler, model_serializer

from rulepack.engine import Finding
from rulepack.errors import OperationalError
from rulepack.utils import StrictModel


class LintError(OperationalError):
    pass


class StepResult(StrictModel):
    """One step's outcome; its JSON lists the messages first under `findings`."""

    ok: bool = Field(
        description="False when the step found a problem or could not finish."
    )
    skipped: str | None = Field(
        default=None, description="Why the step did not run; None when it ran."
    )
    messages: list[str] = Field(
        default_factory=list, description="Diagnostics from a step that went wrong."
    )
    findings: list[Finding] = Field(
        default_factory=list, description="Check matches in the scanned code."
    )

    def has_engine_error(self) -> bool:
        return bool(self.messages)

    @model_serializer(mode="wrap")
    def merge_messages_into_findings(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        data = handler(self)
        messages = data.pop("messages")
        return {**data, "findings": [*messages, *data["findings"]]}
