import typer

from rulepack.cli.report import StepJsonOutput, log_step_messages, report_results
from rulepack.config import resolve_config
from rulepack.core.ports import RuleEngine
from rulepack.injections import build_container
from rulepack.verify import run_local_rule_tests


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    config = resolve_config()
    engine = build_container().get(RuleEngine)
    result = run_local_rule_tests(config, engine=engine)
    log_step_messages(result)
    if not report_results(
        command="test", results={"rule-tests": result}, json_output=json_output
    ):
        raise typer.Exit(1)
