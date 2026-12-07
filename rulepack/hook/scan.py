import logging
from pathlib import Path

from rulepack.lint import cli


def find_user_rules() -> Path | None:
    directory = Path.home() / ".config" / "rulepack" / "lint" / "rules"
    return directory if directory.is_dir() else None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(cli.main(user_rules=find_user_rules()))
