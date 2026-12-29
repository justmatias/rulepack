from pathlib import Path

from rulepack.adapters.runtime import write_text_atomically


def write_settings_file(*, path: Path, text: str) -> None:
    # A symlinked settings file, as in dotfiles setups, keeps its link.
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path=target, text=text)
