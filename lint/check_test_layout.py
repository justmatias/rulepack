import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
EXEMPT_DIRECTORIES = frozenset({"cli", "wheel"})


def find_unmirrored_tests(root: Path) -> list[str]:
    tests_directory = root / "tests"
    package_directory = root / "rulepack"
    violations: list[str] = []
    for test_file in sorted(tests_directory.rglob("*.py")):
        relative = test_file.relative_to(tests_directory)
        # tests/fixtures/ is a sample repo, not part of the suite.
        if relative.parts[0] == "fixtures":
            continue
        if not test_file.name.startswith("test_"):
            if test_file.name.endswith("_test.py"):
                relative_test = test_file.relative_to(root).as_posix()
                violations.append(f"{relative_test}: tests must be named test_*.py")
            continue
        if relative.parts[0] in EXEMPT_DIRECTORIES:
            continue
        module_name = f"{test_file.stem.removeprefix('test_')}.py"
        expected_module = package_directory / relative.parent / module_name
        if not expected_module.is_file():
            relative_test = test_file.relative_to(root).as_posix()
            relative_module = expected_module.relative_to(root).as_posix()
            violations.append(f"{relative_test}: no matching module {relative_module}")
    return violations


def main() -> int:
    violations = find_unmirrored_tests(REPOSITORY_ROOT)
    for violation in violations:
        sys.stderr.write(f"{violation}\n")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
