import typer

from rulepack.cli.report import StepJsonOutput, log_step_messages, report_results
from rulepack.core.ports import ProjectStore, RuleEngine
from rulepack.core.verify import run_local_rule_tests
from rulepack.injections import build_container


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    container = build_container()
    config = container.get(ProjectStore).resolve_config()
    engine = container.get(RuleEngine)
    result = run_local_rule_tests(config=config, engine=engine)
    log_step_messages(result)
    if not report_results(
        command="test", results={"rule-tests": result}, json_output=json_output
    ):
        raise typer.Exit(1)
