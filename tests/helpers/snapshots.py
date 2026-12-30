import json
import re
from pathlib import Path

from syrupy.assertion import SnapshotAssertion
from syrupy.matchers import path_type


def scrub_roots(
    *, snapshot: SnapshotAssertion, placeholders: dict[Path, str]
) -> SnapshotAssertion:
    """Replace each root, plain or JSON-escaped, and normalize what follows it."""
    spellings: dict[str, str] = {}
    for root, placeholder in placeholders.items():
        for spelling in (str(root), str(root.resolve()), root.as_posix()):
            spellings[spelling] = placeholder
            spellings[json.dumps(spelling)[1:-1]] = placeholder
    pattern = re.compile(
        "("
        + "|".join(re.escape(root) for root in sorted(spellings, key=len, reverse=True))
        + r")([^\s:\"'`]*)"
    )

    def scrub(data: str, _: object) -> str:
        return pattern.sub(
            lambda match: (
                spellings[match.group(1)]
                + match.group(2).replace("\\\\", "/").replace("\\", "/")
            ),
            data,
        )

    return snapshot.with_defaults(matcher=path_type(types=(str,), replacer=scrub))
