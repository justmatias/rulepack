from pathlib import Path

from rulepack.config import PackOverrides
from rulepack.rules.selection import RuleSelection
from rulepack.sgconfig import RuleDocument


def build_rule_document(check_id: str, language: str | None = None) -> RuleDocument:
    body: dict[object, object] = {"id": check_id}
    if language is not None:
        body["language"] = language
    return RuleDocument(id=check_id, body=body)


def build_language_selection(*languages: str) -> RuleSelection:
    documents = [
        build_rule_document(f"rule-{index}", language)
        for index, language in enumerate(languages)
    ]
    return RuleSelection(
        project_checks=[
            (Path(f"{document.id}.yml"), document) for document in documents
        ],
        local_ids={document.id for document in documents},
        checks={},
        exclusions={},
        user_checks=[],
        overrides=PackOverrides(),
    )
