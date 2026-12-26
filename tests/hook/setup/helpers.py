from pydantic import BaseModel, Field


class LayoutCase(BaseModel):
    like: str = Field(description="Text of the file being rewritten.")
    rendered: str = Field(description="The new document in that layout.")


LAYOUT_CASES = {
    "new": LayoutCase(like="", rendered='{\n  "a": "é"\n}\n'),
    "tabs": LayoutCase(like='{\n\t"b": 1\n}\n', rendered='{\n\t"a": "é"\n}\n'),
    "crlf": LayoutCase(
        like='{\r\n    "b": 1\r\n}\r\n', rendered='{\r\n    "a": "é"\r\n}\r\n'
    ),
    "no final newline": LayoutCase(like='{\n  "b": 1\n}', rendered='{\n  "a": "é"\n}'),
}
