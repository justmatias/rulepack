from rulepack.sgconfig import RuleDocument


def build_rule_document(check_id: str) -> RuleDocument:
    return RuleDocument(id=check_id, body={"id": check_id})
