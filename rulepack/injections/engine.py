# Imports are local to each builder, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from rulepack.core.ports import RuleEngine


def build_rule_engine() -> RuleEngine:
    from rulepack.adapters.engine import AstGrepEngine

    return AstGrepEngine()
