# Windows fails a process launch past ~32k command-line characters (WinError 206).
ARGV_CHAR_BUDGET = 24_000


def batch_paths_for_argv(paths: list[str]) -> list[list[str]]:
    """Split paths into batches that each fit on one command line."""
    batches: list[list[str]] = [[]]
    size = 0
    for path in paths:
        if batches[-1] and size + len(path) + 1 > ARGV_CHAR_BUDGET:
            batches.append([])
            size = 0
        batches[-1].append(path)
        size += len(path) + 1
    return batches
