import json
import re
from pathlib import Path

from pydantic import Field

from rulepack.utils import StrictModel, write_text_atomically

from .discovery import HOOK_FILE, HookRegistration, list_registrations
from .harnesses import HarnessSetup


class SettingsFile(StrictModel):
    text: str = Field(description="File content, empty when the file is missing.")
    document: dict[str, object] = Field(description="The parsed content.")
    registrations: list[HookRegistration] = Field(
        description="The rulepack hooks the file registers."
    )


def read_settings_file(*, harness: HarnessSetup, path: Path) -> SettingsFile:
    """Raises OSError or ValueError for a file that is not safe to rewrite."""
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        text = ""
    document = HOOK_FILE.validate_json(text) if text.strip() else {}
    return SettingsFile(
        text=text,
        document=document,
        registrations=list_registrations(harness=harness, document=document),
    )


def render_settings(*, document: dict[str, object], like: str) -> str:
    """JSON with the indentation, line endings and final newline of `like`."""
    indented = re.search(r"^[ \t]+(?=\S)", like, re.MULTILINE)
    indent = indented.group() if indented else 2
    text = json.dumps(document, indent=indent, ensure_ascii=False)
    if not like.strip() or like.endswith("\n"):
        text += "\n"
    return text.replace("\n", "\r\n") if "\r\n" in like else text


def write_settings_file(*, path: Path, text: str) -> None:
    # A symlinked settings file, as in dotfiles setups, keeps its link.
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomically(path=target, text=text)
