import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def _write_checks_dir_config(write_config: Callable[..., Path]) -> None:
    write_config('checks_dir = "checks"\n')


@pytest.fixture(
    params=[
        'rule_dir = "rules"\n',
        '[scan]\nexcludes = ["generated/**"]\n',
        'rules_dir = "rules"\n',
        'sgconfig = "lint/sgconfig.yml"\n',
    ],
    ids=["top-level", "nested", "removed-key", "removed-sgconfig"],
)
def unknown_key_config(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        'git = "https://example.invalid/team.git"\nref = "main"\npath = "team"\n',
        "",
        'git = "--no-such-flag-probe"\nref = "main"\n',
        'git = "https://example.invalid/team.git"\nref = "--no-such-flag-probe"\n',
        'git = "https://example.invalid/team.git"\n',
        'path = "team"\nref = "main"\n',
    ],
    ids=[
        "git-and-path",
        "neither",
        "option-url",
        "option-ref",
        "git-without-ref",
        "path-with-ref",
    ],
)
def invalid_source(request: pytest.FixtureRequest) -> str:
    return f"[sources.team]\n{request.param}"


@pytest.fixture
def _change_to_git_repository(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repository)


@pytest.fixture
def _write_path_source_config(write_config: Callable[..., Path]) -> None:
    write_config('[sources.team]\npath = "packs/team"\n')


@pytest.fixture
def write_rule(git_repository: Path) -> Callable[..., None]:
    """Write one file to the repo's lint/rules folder."""

    def write(content: str, name: str = "sample.yml") -> None:
        rules = git_repository / "lint" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(content, encoding="utf-8")

    return write


@pytest.fixture(
    params=[
        "sg: summary|rule: effectiveRuleCount=1,skippedRuleCount=0\n",
        "sg: entity|rule|sample: finalSeverity=Hint\n",
    ],
    ids=["no-severity-line", "no-rule-summary"],
)
def _stub_unrecognized_inspect_output(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 0, "", request.param)
    monkeypatch.setattr(
        "rulepack.lint.rule_inspection.run_tool", lambda **kwargs: completed
    )
