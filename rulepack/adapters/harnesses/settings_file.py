from pathlib import Path

from rulepack.adapters.runtime import write_text_atomically


def write_settings_file(*, path: Path, text: str) -> None:
    # A symlinked settings file may point into a folder that does not exist yet.
    path.resolve().parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path=path, text=text)
