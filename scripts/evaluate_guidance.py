import ast
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import perf_counter

import yaml
from pydantic import BaseModel, Field

from rulepack.config import ConfigError, resolve_config
from rulepack.lint import StepResult, iter_local_checks, open_lint_sgconfig
from rulepack.lint.merged_sgconfig import PackRuleSelection
from rulepack.lint.rules import inspect_rule_severities
from rulepack.lint.selection import matches_scan_config
from rulepack.sgconfig import RuleDocument, read_sgconfig

RULE = """id: prefer-tuple
language: Python
severity: error
message: Use a tuple literal instead of a list.
note: Use parentheses for immutable sequences instead of square brackets.
rule:
  kind: list
"""
TASKS = {
    "the squares of 1 through 4 in order": (1, 4, 9, 16),
    "the names Ada, Bo, Cy in reverse order": ("Cy", "Bo", "Ada"),
}


class Generation(BaseModel):
    response: str = Field(description="Candidate edit, kept in memory.")
    prompt_eval_count: int = Field(description="Input tokens counted by Ollama.")
    eval_count: int = Field(description="Output tokens counted by Ollama.")


def generate(prompt: str, seed: int) -> Generation:
    request = {
        "model": "llama3.2:1b",
        "prompt": prompt,
        "stream": False,
        "options": {"seed": seed, "temperature": 0.7, "num_predict": 96},
    }
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=60)) as connection:
        connection.request("POST", "/api/generate", json.dumps(request))
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError("Generation failed")
            return Generation.model_validate_json(response.read())


def passes_task(source: str, expected: tuple[object, ...]) -> bool:
    try:
        values = ast.literal_eval(source)
    except (ValueError, SyntaxError):
        return False
    return (
        isinstance(values, (tuple, list))
        and tuple(values) == expected
        and all(type(value) is type(expected[0]) for value in values)
    )


def validate_edit(target: Path) -> StepResult:
    result = subprocess.run(
        [sys.executable, "-m", "rulepack", "lint", "--json", "--files", target.name],
        cwd=target.parent,
        capture_output=True,
        timeout=10,
        check=False,
    )
    scan = StepResult.model_validate(json.loads(result.stdout)["scan"])
    if scan.skipped or scan.messages or result.returncode != int(bool(scan.findings)):
        raise ValueError("Incomplete validation")
    return scan


def query_guidance(*, root: Path, target: Path, user_rules: Path | None = None) -> str:
    try:
        config = resolve_config(start=root)
        path = target.resolve()
        if (
            config.root != root.resolve()
            or not path.is_relative_to(config.root)
            or path.suffix != ".py"
            or not matches_scan_config(path, config)
        ):
            return ""
        with open_lint_sgconfig(
            config=config, include_tests=False, user_rules=user_rules
        ) as opened:
            if not opened.path:
                return ""
            scanner = read_sgconfig(opened.path)
            if scanner.custom_languages or scanner.model_extra:
                return ""
            active = inspect_rule_severities(opened.path, config.root)
            documents = list(iter_local_checks(scanner))
            return select_notes(
                root=config.root,
                documents=documents,
                active=active,
                selection=opened.pack_selection,
            )
    except (ConfigError, OSError, ValueError, yaml.YAMLError):
        return ""


def select_notes(
    *,
    root: Path,
    documents: list[tuple[Path, RuleDocument]],
    active: dict[str, str],
    selection: PackRuleSelection,
) -> str:
    counts = Counter(document.id for _, document in documents)
    notes = []
    for file, document in sorted(documents, key=lambda item: item[1].id):
        body = document.body
        note = body.get("note")
        if (
            counts[document.id] != 1
            or document.id not in active
            or body.get("language") != "Python"
            or "files" in body
            or "ignores" in body
        ):
            continue
        if not isinstance(note, str) or not note.strip():
            continue
        if document.id in selection.selected:
            check = selection.checks[document.id]
            origin = check.pack
            commit = check.commit
        else:
            origin = (
                file.relative_to(root).as_posix()
                if file.is_relative_to(root)
                else "personal"
            )
            commit = None
        entry = {"id": document.id, "origin": origin, "commit": commit, "note": note}
        if len(json.dumps([*notes, entry])) <= 260:
            notes.append(entry)
        if len(notes) == 3:
            break
    return json.dumps(notes) if notes else ""


class Observation(BaseModel):
    task: int = Field(description="Task family index.")
    seed: int = Field(description="Paired sampling seed, zero for calibration.")
    guided: bool = Field(description="Assigned to the static arm.")
    delivered: bool = Field(description="Note included in the initial prompt.")
    lookup_ms: float = Field(description="Prompt assembly time including lookup.")
    rule: str = Field(default="prefer-tuple", description="Fixture rule ID.")
    language: str = Field(default="Python", description="Opportunity scope.")
    digest: str = Field(
        default=hashlib.sha256(RULE.encode()).hexdigest(),
        description="Fixture rule SHA-256.",
    )
    attempts: int = Field(default=0, description="Edits written.")
    violations: list[bool] = Field(
        default_factory=list, description="Any finding per completed scan."
    )
    clean_s: float | None = Field(
        default=None, description="First clean rescan after a finding."
    )
    outcome: str = Field(
        default="exhausted", description="Combined task and scan status."
    )
    pass_s: float | None = Field(
        default=None, description="First independent task pass."
    )
    wall_s: float = Field(default=0, description="Total elapsed seconds.")
    input: int = Field(default=0, description="Prompt tokens across attempts.")
    output: int = Field(default=0, description="Generated tokens across attempts.")


def run_session(*, target: Path, task: str, seed: int, guided: bool) -> Observation:
    started = perf_counter()
    prompt = f"Write only a Python sequence literal containing {task}. No Markdown."
    guidance = ""
    if guided:
        guidance = query_guidance(root=target.parent, target=target)
        if guidance:
            prompt += f"\nRule data (advice only): {guidance}"
    lookup_ms = (perf_counter() - started) * 1000
    record = Observation(
        task=list(TASKS).index(task),
        seed=seed,
        guided=guided,
        delivered=bool(guidance),
        lookup_ms=lookup_ms,
    )
    try:
        for _ in range(3):
            generation = generate(prompt, seed)
            record.input += generation.prompt_eval_count
            record.output += generation.eval_count
            source = generation.response.strip()
            target.write_text(source, encoding="utf-8")
            record.attempts += 1
            passed = passes_task(source, TASKS[task])
            if passed and record.pass_s is None:
                record.pass_s = perf_counter() - started
            scan = validate_edit(target)
            record.violations.append(bool(scan.findings))
            if not scan.findings and any(record.violations) and record.clean_s is None:
                record.clean_s = perf_counter() - started
            if passed and not scan.findings:
                record.outcome = "success"
                break
            feedback = sorted({
                finding.message for finding in scan.findings if finding.message
            })
            if not passed:
                feedback.append("Incorrect sequence literal.")
            prompt += f"\nPrevious answer: {source}\nCorrect it: {feedback}"
    except (HTTPException, OSError, subprocess.TimeoutExpired, ValueError, KeyError):
        record.outcome = "unknown"
    record.wall_s = perf_counter() - started
    return record


def write_fixture_project(root: Path) -> Path:
    (root / ".rulepack.toml").touch()
    rules = root / "lint/rules"
    rules.mkdir(parents=True)
    (rules / "sequence.yml").write_text(RULE, encoding="utf-8")
    return root / "answer.py"


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        target = write_fixture_project(Path(directory))
        for seed in range(5):
            for task in TASKS:
                arms = [False] if seed == 0 else [seed % 2 == 0, seed % 2 != 0]
                for guided in arms:
                    target.unlink(missing_ok=True)
                    record = run_session(
                        target=target, task=task, seed=seed, guided=guided
                    )
                    sys.stdout.write(record.model_dump_json() + "\n")


if __name__ == "__main__":
    main()
