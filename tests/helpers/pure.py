from pathlib import Path

from rulepack.core.models.rules import RuleDocument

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


def list_relative_names(paths: list[Path], repository: Path) -> list[str]:
    return [path.relative_to(repository).as_posix() for path in paths]


def build_rule_document(check_id: str) -> RuleDocument:
    return RuleDocument(id=check_id, body={"id": check_id})
