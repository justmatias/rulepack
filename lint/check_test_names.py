import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def find_invalid_test_names(root: Path) -> list[str]:
    tests_directory = root / "tests"
    violations: list[str] = []
    for test_file in sorted(tests_directory.rglob("*_test.py")):
        relative = test_file.relative_to(tests_directory)
        # tests/fixtures/ is a sample repo, not part of the suite.
        if relative.parts[0] == "fixtures":
            continue
        relative_test = test_file.relative_to(root).as_posix()
        violations.append(f"{relative_test}: tests must be named test_*.py")
    return violations


def main() -> int:
    violations = find_invalid_test_names(REPOSITORY_ROOT)
    for violation in violations:
        sys.stderr.write(f"{violation}\n")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
