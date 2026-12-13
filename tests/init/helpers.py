import io
import string
from pathlib import Path

import tomlkit
import yaml
from hypothesis import strategies as st
from pydantic import BaseModel, Field


def read_tree(repository: Path) -> dict[str, str]:
    return {
        path.relative_to(repository).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(repository.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(repository).parts
    }


class TerminalInput(io.StringIO):
    """A stdin that reports being a terminal, as when a person runs the command."""

    def isatty(self) -> bool:
        return True


class EditedFile(BaseModel):
    """An existing file that init reads before it adds to it."""

    path: Path = Field(description="The file init reads.")
    option: str = Field(description="The init option that makes init read the file.")


class UnusableConfig(BaseModel):
    """A config file init cannot extend, and the error it should report."""

    path: Path
    content: str
    message: str


KEYS = st.text(string.ascii_lowercase + "_", min_size=1, max_size=8)
TEXT = st.text(st.characters(exclude_categories=["Cc", "Cs"]), max_size=20)
SCALARS = st.one_of(st.booleans(), st.integers(), TEXT)
VALUES = st.recursive(
    SCALARS,
    lambda children: (
        st.lists(children, max_size=3) | st.dictionaries(KEYS, children, max_size=3)
    ),
    max_leaves=6,
)
HOOKS = st.lists(
    st.fixed_dictionaries({"id": KEYS}, optional={"args": st.lists(TEXT, max_size=2)}),
    min_size=1,
    max_size=2,
)
REPOS = st.lists(
    st.fixed_dictionaries({"repo": TEXT, "rev": TEXT, "hooks": HOOKS}),
    min_size=1,
    max_size=3,
)


@st.composite
def pre_commit_configs(draw: st.DrawFn) -> str:
    """A valid pre-commit config with a nonempty `repos:` list anywhere in it."""
    others = list(
        draw(st.dictionaries(KEYS.filter(lambda key: key != "repos"), VALUES)).items()
    )
    position = draw(st.integers(min_value=0, max_value=len(others)))
    others.insert(position, ("repos", draw(REPOS)))
    return yaml.safe_dump(
        dict(others),
        sort_keys=False,
        allow_unicode=draw(st.booleans()),
        default_flow_style=draw(st.sampled_from([False, None])),
        indent=draw(st.integers(min_value=2, max_value=4)),
        width=draw(st.integers(min_value=20, max_value=80)),
        explicit_start=draw(st.booleans()),
        explicit_end=draw(st.booleans()),
    )


# "lint-rules-changed" is never defined, so init always has a task to add.
TASK_NAMES = KEYS | st.just("lint-rules")
TASKS = st.dictionaries(
    TASK_NAMES, TEXT | st.fixed_dictionaries({"cmd": TEXT}), max_size=3
)
PYPROJECTS = st.builds(
    tomlkit.dumps,
    st.fixed_dictionaries(
        {"project": st.fixed_dictionaries({"name": TEXT})},
        optional={
            "tool": st.fixed_dictionaries(
                {},
                optional={
                    "poe": st.fixed_dictionaries({}, optional={"tasks": TASKS}),
                    "other": st.dictionaries(KEYS, SCALARS, max_size=3),
                },
            ),
        },
    ),
).flatmap(lambda text: st.sampled_from([text, text.rstrip("\n")]))
