from rulepack.core.verify import run_local_rule_tests
from rulepack.injections import build_project_store, build_rule_engine

# Intra-package import within adapters/cli (absolute import is a deep import).
# ast-grep-ignore: no-parent-relative-import
from ..report import StepJsonOutput, report_step


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    config = build_project_store().resolve_config()
    engine = build_rule_engine()
    result = run_local_rule_tests(config=config, engine=engine)
    report_step(command="test", name="rule-tests", step=result, json_output=json_output)
