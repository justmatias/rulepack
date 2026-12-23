import typer

from rulepack.cli.report import StepJsonOutput, log_step_messages, report_results
from rulepack.config import resolve_config
from rulepack.lint import OutputFormat
from rulepack.verify import run_local_rule_tests


def run(*, json_output: StepJsonOutput = False) -> None:
    """Run the project's local ast-grep rule tests."""
    output = OutputFormat.JSON if json_output else OutputFormat.TEXT
    config = resolve_config()
    result = run_local_rule_tests(config)
    log_step_messages(result)
    report_results(command="test", results={"rule-tests": result}, output=output)
    if not result.ok:
        raise typer.Exit(1)
