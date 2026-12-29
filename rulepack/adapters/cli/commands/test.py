import typer

from rulepack.core.ports import ProjectStore, RuleEngine
from rulepack.core.verify import run_local_rule_tests
from rulepack.injections import build_container

# Intra-package import within adapters/cli (absolute import is a deep import).
# ast-grep-ignore: no-parent-relative-import
from ..report import StepJsonOutput, log_step_messages, report_results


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
