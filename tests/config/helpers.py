import string
from pathlib import Path

from hypothesis import strategies as st

# Absolute, so resolving them against the config file leaves them unchanged.
ABSOLUTE_PATHS = st.lists(
    st.text(string.ascii_lowercase + string.digits + "_-", min_size=1, max_size=8),
    min_size=1,
    max_size=3,
).map(lambda parts: Path.cwd().joinpath(*parts).as_posix())
# Dotted names must stay whole in tables keyed by names the user chose.
NAMES = st.lists(
    st.text(string.ascii_lowercase + "-", min_size=1, max_size=5),
    min_size=1,
    max_size=2,
).map(".".join)
TEXT = st.text(st.characters(exclude_categories=["Cc", "Cs"]), max_size=10)
TEXTS = st.lists(TEXT, max_size=3)
PROJECT_CONFIGS = st.fixed_dictionaries(
    # The default checks_dir is relative, so the file always sets it.
    {"checks_dir": ABSOLUTE_PATHS},
    optional={
        "packs": TEXTS,
        "sources": st.dictionaries(
            NAMES,
            st.one_of(
                st.fixed_dictionaries({"git": TEXT, "ref": TEXT}),
                st.fixed_dictionaries({"path": ABSOLUTE_PATHS}),
            ),
            max_size=3,
        ),
        "pack_overrides": st.fixed_dictionaries(
            {},
            optional={
                "disable": TEXTS,
                "severity": st.dictionaries(
                    NAMES, st.sampled_from(["error", "warning", "info", "hint"])
                ),
            },
        ),
        "scan": st.fixed_dictionaries(
            {}, optional={"exclude": TEXTS, "extensions": TEXTS}
        ),
        "fixtures": st.fixed_dictionaries(
            {}, optional={"invalid": st.lists(ABSOLUTE_PATHS, max_size=3)}
        ),
        "source_lint": st.fixed_dictionaries(
            {}, optional={"require_examples": st.booleans()}
        ),
        "hooks": st.fixed_dictionaries(
            {},
            optional={
                "enabled": st.booleans(),
                "timeout": st.floats(min_value=0.001, max_value=1e9),
            },
        ),
        "changed": st.fixed_dictionaries({}, optional={"base_ref": TEXT}),
    },
)
