import json
import string
from pathlib import Path

from hypothesis import strategies as st
from pydantic import BaseModel, Field

from rulepack.engine import Finding
from rulepack.hook import (
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    FindingsReport,
    ProjectScan,
)
from rulepack.lint import StepResult

RETRIEVAL_COMMAND = "rulepack lint --json"


def render_findings(
    *,
    findings: list[Finding] | None = None,
    messages: list[str] | None = None,
    notes: bool = False,
    budget: int = STOP_CHAR_BUDGET,
    command: str = RETRIEVAL_COMMAND,
) -> FindingsReport:
    scan = StepResult(ok=False, findings=findings or [], messages=messages or [])
    return FindingsFormatter(
        include_notes=notes,
        char_budget=budget,
        retrieval_command=command,
    ).format([ProjectScan(scan=scan)])


def write_json(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def write_user_rule(*, user_home: Path, lint_sandbox: Path, rule_id: str) -> None:
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    sample = (lint_sandbox / "lint" / "rules" / "sample-error.yml").read_text(
        encoding="utf-8"
    )
    rule = "\n".join(
        "message: Personal rule finding" if line.startswith("message:") else line
        for line in sample.splitlines()
    )
    (rules / f"{rule_id}.yml").write_text(
        rule.replace("id: sample-error", f"id: {rule_id}"), encoding="utf-8"
    )


class GeneratedPatch(BaseModel):
    text: str = Field(description="An apply_patch command.")
    edited_paths: list[str] = Field(
        description="The files it adds or updates, after any move, in order."
    )


PATHS = st.lists(
    st.one_of(
        st.text(string.ascii_lowercase + string.digits + "_-.", min_size=1, max_size=8),
        # The header ends at the first separator, so a path may hold another.
        st.just("notes: draft"),
    ),
    min_size=1,
    max_size=3,
).map("/".join)
PADDING = st.sampled_from(["", " ", "\t "])
HEADERS = st.sampled_from([
    "*** Add File: ",
    "*** Update File: ",
    "*** Delete File: ",
    "*** Move to: ",
])
# File content that a parser reading it as headers would mistake for an edit.
CONTENT = st.one_of(
    st.text(st.characters(exclude_characters="\r\n", exclude_categories=["Cs"])),
    st.builds("".join, st.tuples(HEADERS, PATHS)),
)


@st.composite
def generate_patches(draw: st.DrawFn) -> GeneratedPatch:
    lines = ["*** Begin Patch"]
    edited_paths: list[str] = []
    in_update_hunk = False
    for _ in range(draw(st.integers(0, 15))):
        operation = draw(
            st.sampled_from(["add", "update", "move", "delete", "stray-move", "other"])
        )
        if in_update_hunk and operation == "stray-move":
            operation = "other"
        # Inside an update hunk, leading whitespace marks a context line instead.
        indent = "" if in_update_hunk else draw(PADDING)
        path = draw(PATHS)
        header = {
            "add": "Add File",
            "update": "Update File",
            "move": "Update File",
            "delete": "Delete File",
            "stray-move": "Move to",
            "other": draw(st.sampled_from(["End of File", "Frobnicate File: x"])),
        }[operation]
        lines.append(f"{indent}*** {header}: {path}{draw(PADDING)}")
        if operation == "move":
            path = draw(PATHS)
            lines.append(f"*** Move to: {path}{draw(PADDING)}")
        if operation == "add":
            lines += [f"+{line}" for line in draw(st.lists(CONTENT, max_size=3))]
        if operation in {"update", "move"}:
            lines.append("@@")
            prefixed = st.tuples(st.sampled_from(" +-"), CONTENT).map("".join)
            lines += draw(st.lists(prefixed, max_size=3))
        if operation in {"add", "update", "move"}:
            edited_paths.append(path)
        if operation != "other":
            in_update_hunk = operation in {"update", "move"}
    lines.append("*** End Patch")
    return GeneratedPatch(text="\n".join(lines), edited_paths=edited_paths)
