from pathlib import Path

from rulepack.config import PackOverrides
from rulepack.packs import PackCheck
from rulepack.rules.selection import RuleSelection
from rulepack.sgconfig import RuleDocument


def build_rule_document(check_id: str, language: str | None = None) -> RuleDocument:
    body: dict[object, object] = {"id": check_id}
    if language is not None:
        body["language"] = language
    return RuleDocument(id=check_id, body=body)


def build_selection(
    *,
    project_documents: list[RuleDocument] | None = None,
    pack_documents: list[RuleDocument] | None = None,
    user_documents: list[RuleDocument] | None = None,
) -> RuleSelection:
    project_documents = project_documents or []
    pack_documents = pack_documents or []
    user_documents = user_documents or []
    return RuleSelection(
        project_checks=[
            (Path(f"{document.id}.yml"), document) for document in project_documents
        ],
        local_ids={document.id for document in project_documents},
        checks={
            document.id: PackCheck(
                pack="fixture/sample", document=document, commit=None
            )
            for document in pack_documents
        },
        exclusions={},
        user_checks=[user_documents] if user_documents else [],
        overrides=PackOverrides(),
    )


def build_language_selection(*languages: str) -> RuleSelection:
    return build_selection(
        project_documents=[
            build_rule_document(f"rule-{index}", language)
            for index, language in enumerate(languages)
        ]
    )
