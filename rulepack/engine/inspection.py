import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel, Field

from .outcome import EngineError, InspectionOutcome
from .process import find_tool, run_tool


class InspectLine(BaseModel):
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
    return "\n".join(
        line for line in stderr.splitlines() if not line.startswith("sg: ")
    )


def select_entities(lines: list[InspectLine], entity: str) -> list[InspectLine]:
    return [
        line for line in lines if line.granularity == "entity" and line.entity == entity
    ]


def parse_inspection(completed: subprocess.CompletedProcess[str]) -> InspectionOutcome:
    """Parse `ast-grep scan --inspect entity` stderr into rule severities by ID."""
    if completed.returncode:
        return EngineError(messages=[completed.stderr.strip()])
    try:
        rules = select_entities(parse_inspect_lines(completed.stderr), "rule")
        return {line.identifier: line.fields["finalSeverity"].lower() for line in rules}
    except (KeyError, ValueError) as error:
        return EngineError(messages=[f"ast-grep --inspect rule line lacks {error}"])


def parse_file_inspection(
    completed: subprocess.CompletedProcess[str],
) -> set[Path] | EngineError:
    """Parse `ast-grep scan --inspect entity` stderr into the files a rule applies to.

    A scan with findings exits nonzero, so success is the file summary line.
    """
    try:
        lines = parse_inspect_lines(completed.stderr)
        if not any(
            line.granularity == "summary" and line.entity == "file" for line in lines
        ):
            return EngineError(messages=[completed.stderr.strip()])
        selected = {
            Path(line.identifier)
            for line in select_entities(lines, "file")
            if int(line.fields["appliedRuleCount"])
        }
    except ValueError:
        return EngineError(messages=[completed.stderr.strip()])
    except KeyError as error:
        return EngineError(messages=[f"ast-grep --inspect file line lacks {error}"])
    if completed.stdout.strip() and not selected:
        return EngineError(
            messages=["ast-grep reported matches without applicable files"]
        )
    return selected


def run_inspection(
    *, root: Path, sgconfig: Path, enable_all: bool
) -> InspectionOutcome:
    executable = find_tool("ast-grep")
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


def run_file_inspection(
    *, root: Path, sgconfig: Path, files: list[Path]
) -> set[Path] | EngineError:
    """The files ast-grep applies at least one rule in `sgconfig` to."""
    completed = run_tool(
        command=[
            find_tool("ast-grep"),
            "scan",
            "-c",
            str(sgconfig),
            "--inspect",
            "entity",
            "--json=stream",
            "--",
            *[str(path) for path in files],
        ],
        root=root,
    )
    return parse_file_inspection(completed)
