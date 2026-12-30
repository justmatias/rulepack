import json
import sys
from typing import TextIO


def write_to_stream(stream: TextIO, output: str) -> None:
    """Write `output`, escaping characters the stream's encoding cannot hold."""
    encoding = stream.encoding or "utf-8"
    stream.write(output.encode(encoding, errors="backslashreplace").decode(encoding))


def write_output(text: str) -> None:
    write_to_stream(sys.stdout, text)


def write_json_output(payload: object, *, indent: int | None = None) -> None:
    separators = (",", ":") if indent is None else None
    write_output(json.dumps(payload, indent=indent, separators=separators) + "\n")
