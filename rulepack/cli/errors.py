import yaml

from rulepack.errors import OperationalError

OPERATIONAL_ERRORS = (OperationalError, yaml.YAMLError, OSError)
