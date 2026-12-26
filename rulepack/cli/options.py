from typing import Annotated

import typer

StepJsonOutput = Annotated[
    bool,
    typer.Option("--json", help="Print {step: {ok, skipped, findings}} as JSON."),
]
