import yaml


class OperationalError(Exception):
    """Expected operational failure reported to the CLI without a traceback."""


class ConfigError(OperationalError):
    pass


class LintError(OperationalError):
    pass


class DeadlineExceededError(TimeoutError):
    """The time budget of the active deadline ran out."""


# What a command reports as a failure message instead of a traceback.
OPERATIONAL_ERRORS = (OperationalError, yaml.YAMLError, OSError)
