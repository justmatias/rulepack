import shutil
import subprocess
from pathlib import Path

SAMPLE_REPOSITORY = Path(__file__).resolve().parent / "fixtures"
SAMPLE_CHECKS = SAMPLE_REPOSITORY / "lint"
SAMPLE_ERROR = SAMPLE_REPOSITORY / "invalid" / "sample_error.py"
INVERTED_SAMPLE_ERROR_TEST = (
    "id: sample-error\n"
    "valid:\n"
    "  - |\n"
    "    try:\n"
    "        run()\n"
    "    except:\n"
    "        pass\n"
    "invalid:\n"
    "  - 'x = 1'\n"
)


def find_git_maintenance_locks_to_ignore(directory: str, names: list[str]) -> set[str]:
    is_git_objects_directory = Path(directory).parts[-2:] == (".git", "objects")
    if not is_git_objects_directory:
        return set()
    return {"maintenance.lock"} & set(names)


def run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)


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
    """Record `origin/<branch>` as the remote's default branch, as a clone does."""
    run_git(
        repository,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        f"refs/remotes/origin/{branch}",
    )


def make_git_repository(repository: Path) -> Path:
    (repository / ".git").mkdir(parents=True)
    return repository


def init_git_repository(repository: Path) -> Path:
    run_git(repository, "init", "--quiet", "--initial-branch=main")
    run_git(repository, "config", "user.email", "tests@example.invalid")
    run_git(repository, "config", "user.name", "Tests")
    run_git(repository, "config", "commit.gpgsign", "false")
    run_git(repository, "add", "--all")
    run_git(repository, "commit", "--quiet", "--allow-empty", "-m", "initial")
    return repository


def list_relative_names(paths: list[Path], repository: Path) -> list[str]:
    return [path.relative_to(repository).as_posix() for path in paths]


def write_config_file(
    *, repository: Path, content: str, name: str = ".rulepack.toml"
) -> Path:
    path = repository / name
    path.write_text(content, encoding="utf-8")
    return path


def write_consumer(repository: Path, source_settings: str) -> None:
    repository.mkdir()
    (repository / "target.py").write_bytes(SAMPLE_ERROR.read_bytes())
    (repository / ".rulepack.toml").write_text(
        'packs = ["team/python-core"]\n\n[sources.team]\n' + source_settings,
        encoding="utf-8",
    )


def write_source(
    *, root: Path, packs: dict[str, list[str]], manifest: str = ""
) -> None:
    """A source folder: a packs.toml and the sample checks and tests it lists."""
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
    """Commit the work folder and push it to a bare repo; return the bare repo's URL."""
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


def write_broken_rule(repository: Path) -> None:
    """Write an ast-grep rule file that ast-grep cannot parse."""
    rules = repository / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    (rules / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


def write_user_rule(
    *,
    user_home: Path,
    rule_id: str,
    severity: str = "error",
) -> None:
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    sample = (SAMPLE_CHECKS / "rules" / "sample-error.yml").read_text(encoding="utf-8")
    lines = []
    for line in sample.splitlines():
        if line.startswith("message:"):
            lines.append("message: Personal rule finding")
        elif line.startswith("severity:"):
            lines.append(f"severity: {severity}")
        else:
            lines.append(line)
    rule = "\n".join(lines)
    (rules / f"{rule_id}.yml").write_text(
        rule.replace("id: sample-error", f"id: {rule_id}"), encoding="utf-8"
    )
