from pydantic import ValidationError

from rulepack.errors import OperationalError
from rulepack.utils import load_settings


def check_runtime_settings() -> None:
    """Raise an operational error naming each invalid RULEPACK_* variable."""
    try:
        load_settings()
    except ValidationError as error:
        problems = "; ".join(
            f"invalid {problem['loc'][0]}={problem['input']!r}: {problem['msg']}"
            for problem in error.errors()
        )
        raise OperationalError(problems) from None
