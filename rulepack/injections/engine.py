# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

from dishka import Provider, Scope

from rulepack.core.ports import RuleEngine


def provide_rule_engine() -> RuleEngine:
    from rulepack.adapters.engine import AstGrepEngine

    return AstGrepEngine()


engine_provider = Provider(scope=Scope.APP)
engine_provider.provide(provide_rule_engine)
