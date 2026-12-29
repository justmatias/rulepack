import re

# The plain scalars ast-grep does not read as strings. PyYAML's YAML 1.1 set
# differs: it reads `on` as a bool, `1:30` and `012` as ints and merges `<<`.
AST_GREP_SCALARS = (
    ("null", r"~|null|Null|NULL|", ["~", "n", "N", ""]),
    ("bool", r"true|True|TRUE|false|False|FALSE", list("tTfF")),
    (
        "int",
        (
            r"[-+]?(?:0|[1-9](?:_?[0-9])*|0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*"
            r"|0[oO][0-7](?:_?[0-7])*|0[bB][01](?:_?[01])*)"
        ),
        list("-+0123456789"),
    ),
    (
        "float",
        (
            r"[-+]?(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
            r"|\.(?:inf|Inf|INF))|\.(?:nan|NaN|NAN)"
        ),
        list("-+.0123456789"),
    ),
)

AST_GREP_RESOLVERS: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
for name, pattern, initials in AST_GREP_SCALARS:
    resolver = (f"tag:yaml.org,2002:{name}", re.compile(rf"^(?:{pattern})$"))
    for initial in initials:
        AST_GREP_RESOLVERS.setdefault(initial, []).append(resolver)
