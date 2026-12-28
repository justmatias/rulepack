import subprocess
import tempfile
from pathlib import Path

from pydantic import Field

from rulepack.utils import StrictModel

from .outcome import EngineError, InspectionOutcome
from .process import describe_exit, locate_tool, run_tool


class InspectLine(StrictModel):
    """One `sg: <granularity>|<entity>|<identifier>: key=value,...` trace line."""

    granularity: str = Field(description="`entity` or `summary`.")
    entity: str = Field(description="`rule`, `file` or `project`.")
    identifier: str = Field(description="Rule ID or file path; empty in summaries.")
    fields: dict[str, str] = Field(description="The line's key=value pairs.")


def parse_inspect_lines(stderr: str) -> list[InspectLine]:
    """Parse the `--inspect` trace lines in ast-grep's stderr, skipping the rest."""
    lines = []
    for line in stderr.splitlines():
        if not line.startswith("sg: "):
            continue
        head, _, values = line.removeprefix("sg: ").rpartition(": ")
        granularity, entity, *identifier = head.split("|", 2)
        lines.append(
            InspectLine(
                granularity=granularity,
                entity=entity,
                identifier="".join(identifier),
                fields=dict(pair.partition("=")[::2] for pair in values.split(",")),
            )
        )
    return lines


def strip_inspect_lines(stderr: str) -> str:
    """The stderr diagnostics without the `--inspect` trace lines."""
    return "".join(
        line for line in stderr.splitlines(keepends=True) if not line.startswith("sg: ")
    )


def select_entities(lines: list[InspectLine], entity: str) -> list[InspectLine]:
    return [
        line for line in lines if line.granularity == "entity" and line.entity == entity
    ]


def has_summary(lines: list[InspectLine], entity: str) -> bool:
    return any(
        line.granularity == "summary" and line.entity == entity for line in lines
    )


def parse_inspection(completed: subprocess.CompletedProcess[str]) -> InspectionOutcome:
    """Parse `ast-grep scan --inspect entity` stderr into rule severities by ID."""
    if completed.returncode:
        message = strip_inspect_lines(completed.stderr).strip() or describe_exit(
            subcommand="scan", returncode=completed.returncode
        )
        return EngineError(messages=[message])
    try:
        lines = parse_inspect_lines(completed.stderr)
        # ast-grep summarizes the rules even when there are none.
        if not has_summary(lines, "rule"):
            return EngineError(messages=["ast-grep --inspect wrote no rule summary"])
        rules = select_entities(lines, "rule")
        return {line.identifier: line.fields["finalSeverity"].lower() for line in rules}
    except (KeyError, ValueError) as error:
        return EngineError(messages=[f"ast-grep --inspect rule line lacks {error}"])


def parse_file_inspection(
    completed: subprocess.CompletedProcess[str],
) -> set[Path] | None:
    """Parse `ast-grep scan --inspect entity` stderr into the files a rule applies to.

    None when the trace cannot say. A scan with findings exits nonzero, so success
    is the file summary line.
    """
    try:
        lines = parse_inspect_lines(completed.stderr)
        if not has_summary(lines, "file"):
            return None
        selected = {
            Path(line.identifier)
            for line in select_entities(lines, "file")
            if int(line.fields["appliedRuleCount"])
        }
    except (KeyError, ValueError):
        return None
    if completed.stdout.strip() and not selected:
        return None
    return selected


def run_inspection(
    *, root: Path, sgconfig: Path, enable_all: bool
) -> InspectionOutcome:
    """The severity of each rule ast-grep loads from `sgconfig`, by ID.

    ast-grep leaves out rule files its ignore files skip. With `enable_all`,
    rules set to off are listed too, each as a warning.
    """
    executable = locate_tool("ast-grep")
    with tempfile.TemporaryDirectory(prefix="rulepack-inspect-") as empty:
        completed = run_tool(
            command=[
                executable,
                "scan",
                "-c",
                str(sgconfig),
                "--inspect",
                "entity",
                *(["--warning"] if enable_all else []),
                empty,
            ],
            root=root,
        )
    return parse_inspection(completed)
