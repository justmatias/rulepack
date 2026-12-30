class OperationalError(Exception):
    """Expected operational failure reported to the CLI without a traceback."""


class ConfigError(OperationalError):
    pass


class LintError(OperationalError):
    pass


class ToolNotFoundError(OperationalError):
    pass


class SessionLockError(OperationalError):
    pass


class DeadlineExceededError(Exception):
    pass


# What a command reports as a failure message instead of a traceback.
OPERATIONAL_ERRORS = (OperationalError, OSError)
