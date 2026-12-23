from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """A model that rulepack builds itself, so an unknown field is a mistake.

    A model that parses outside input, such as agent payloads, hook files,
    ast-grep output or YAML and saved session state, extends `BaseModel` and
    must not reject unknown fields.
    """

    model_config = ConfigDict(extra="forbid")
