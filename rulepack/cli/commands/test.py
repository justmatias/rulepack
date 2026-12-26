import typer

from rulepack.cli.options import StepJsonOutput
from rulepack.cli.report import log_step_messages, report_results
from rulepack.config import resolve_config
from rulepack.verify import run_local_rule_tests


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    config = resolve_config()
    result = run_local_rule_tests(config)
    log_step_messages(result)
    report_results(
        command="test", results={"rule-tests": result}, json_output=json_output
    )
    if not result.ok:
        raise typer.Exit(1)
