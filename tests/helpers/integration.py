import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from rulepack.adapters.storage import FilesystemProjectStore
from tests.helpers.pure import find_git_maintenance_locks_to_ignore

PROJECT_STORE = FilesystemProjectStore()
SAMPLE_REPOSITORY = Path(__file__).resolve().parents[1] / "fixtures"
SAMPLE_CHECKS = SAMPLE_REPOSITORY / "lint"
SAMPLE_ERROR = SAMPLE_REPOSITORY / "invalid" / "sample_error.py"
SAMPLE_WARNING = SAMPLE_REPOSITORY / "invalid" / "sample_warning.py"


def run_command(
    *,
    command: list[str],
    cwd: Path,
    # pylint: disable-next=redefined-builtin  # subprocess.run names it input
    input: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=cwd, input=input, capture_output=True, text=True, check=False
    )


def symlink_or_skip(
    *, link: Path, target: Path | str, target_is_directory: bool = False
) -> None:
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except OSError as error:
        pytest.skip(f"Cannot create symlinks: {error}")


def redirect_git_url(
    *, monkeypatch: pytest.MonkeyPatch, url: str, replacement: str
) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{url}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", replacement)


def run_git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def point_origin_head_at(repository: Path, branch: str) -> None:
    run_git(
        repository,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        f"refs/remotes/origin/{branch}",
    )


def make_git_repository(repository: Path) -> Path:
    (repository / ".git").mkdir(parents=True)
    return repository


def copy_git_template(*, template: Path, destination: Path) -> Path:
    """Copy a repository built once per session into a test's own directory."""
    return shutil.copytree(
        template, destination, ignore=find_git_maintenance_locks_to_ignore
    )


def init_git_repository(repository: Path) -> Path:
    run_git(repository, "init", "--quiet", "--initial-branch=main")
    with (repository / ".git" / "config").open("a", encoding="utf-8") as config:
        config.write(
            "[user]\n\temail = tests@example.invalid\n\tname = Tests\n"
            "[commit]\n\tgpgsign = false\n"
        )
    if any(entry.name != ".git" for entry in repository.iterdir()):
        run_git(repository, "add", "--all")
    run_git(repository, "commit", "--quiet", "--allow-empty", "-m", "initial")
    return repository


def write_config_file(
    *, repository: Path, content: str, name: str = ".rulepack.toml"
) -> Path:
    path = repository / name
    path.write_text(content, encoding="utf-8")
    return path


def write_consumer(repository: Path, source_settings: str) -> None:
    repository.mkdir(exist_ok=True)
    (repository / "target.py").write_bytes(SAMPLE_ERROR.read_bytes())
    (repository / ".rulepack.toml").write_text(
        'packs = ["team/python-core"]\n\n[sources.team]\n' + source_settings,
        encoding="utf-8",
    )


def write_source(
    *, root: Path, packs: dict[str, list[str]], manifest: str = ""
) -> None:
    (root / "lint" / "rules").mkdir(parents=True, exist_ok=True)
    (root / "lint" / "rule-tests").mkdir(parents=True, exist_ok=True)
    tables = "".join(
        f"\n[packs.{name}]\nchecks = {checks!r}\n".replace("'", '"')
        for name, checks in packs.items()
    )
    (root / "packs.toml").write_text(manifest + tables, encoding="utf-8")
    for check in {check for checks in packs.values() for check in checks}:
        (root / "lint" / "rules" / f"{check}.yml").write_bytes(
            (SAMPLE_CHECKS / "rules" / f"{check}.yml").read_bytes()
        )
        test = SAMPLE_CHECKS / "rule-tests" / f"{check}-test.yml"
        if test.is_file():
            (root / "lint" / "rule-tests" / test.name).write_bytes(test.read_bytes())


def publish_source(work: Path, bare: Path) -> str:
    if not (work / ".git").exists():
        init_git_repository(work)
        subprocess.run(
            ["git", "clone", "--quiet", "--bare", str(work), str(bare)], check=True
        )
        run_git(bare, "config", "uploadpack.allowFilter", "true")
        run_git(work, "remote", "add", "origin", str(bare))
    else:
        run_git(work, "add", "--all")
        run_git(work, "commit", "--quiet", "-m", "change")
        run_git(work, "push", "--quiet", "origin", "main")
    return bare.as_uri()


def read_head_commit(repository: Path) -> str:
    return run_git(repository, "rev-parse", "HEAD").strip()


def write_local_rule_and_nested_test(repository: Path) -> Path:
    rules = repository / "lint" / "rules"
    nested_tests = repository / "lint" / "rule-tests" / "nested"
    rules.mkdir(parents=True)
    nested_tests.mkdir(parents=True)
    shutil.copy(SAMPLE_CHECKS / "rules" / "sample-error.yml", rules)
    test_file = nested_tests / "sample-error-test.yml"
    shutil.copy(SAMPLE_CHECKS / "rule-tests" / "sample-error-test.yml", test_file)
    return test_file


def write_user_rule(
    *,
    user_home: Path,
    rule_id: str,
    severity: str = "error",
) -> None:
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    sample = (SAMPLE_CHECKS / "rules" / "sample-error.yml").read_text(encoding="utf-8")
    rule = yaml.safe_load(sample) | {
        "id": rule_id,
        "message": "Personal rule finding",
        "severity": severity,
    }
    (rules / f"{rule_id}.yml").write_text(
        yaml.safe_dump(rule, sort_keys=False), encoding="utf-8"
    )


def write_broken_rule(repository: Path) -> None:
    (repository / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


def write_local_check_with_pack_id(repository: Path) -> None:
    checks = repository / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (checks / "rules" / "local.yml").write_text(
        "id: sample-error\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


def add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )
