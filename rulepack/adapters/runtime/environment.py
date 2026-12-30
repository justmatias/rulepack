import os


def read_environment() -> dict[str, str]:
    return dict(os.environ)


def copy_environment_without(names: frozenset[str]) -> dict[str, str]:
    return {
        name: value for name, value in read_environment().items() if name not in names
    }


def copy_environment_with_path_prefix(directory: str) -> dict[str, str]:
    environment = read_environment()
    entries = [directory, environment.get("PATH")]
    search_path = os.pathsep.join([entry for entry in entries if entry])
    return {**environment, "PATH": search_path}
