class OperationalError(Exception):
    """Expected operational failure reported to the CLI without a traceback."""


class ConfigError(OperationalError):
    pass


class LintError(OperationalError):
    pass


class ToolNotFoundError(OperationalError):
    """A tool rulepack runs is not installed."""


class SessionLockError(OperationalError):
    """The session lock file cannot be opened or locked."""


class DeadlineExceededError(TimeoutError):
    """The time budget of the active deadline ran out."""


# What a command reports as a failure message instead of a traceback.
OPERATIONAL_ERRORS = (OperationalError, OSError)
