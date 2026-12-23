import json
import sys

from rulepack.utils import write_to_stream


def write_output(text: str) -> None:
    """Write `text` to stdout, escaping characters its encoding cannot hold."""
    write_to_stream(sys.stdout, text)


def write_json_output(payload: object, *, indent: int | None = None) -> None:
    """Write `payload` to stdout as JSON: compact, or indented by `indent`."""
    separators = (",", ":") if indent is None else None
    write_output(json.dumps(payload, indent=indent, separators=separators) + "\n")
