import logging
from pathlib import Path


def find_user_rules() -> Path | None:
    directory = Path.home() / ".config" / "rulepack" / "lint" / "rules"
    return directory if directory.is_dir() else None


if __name__ == "__main__":
    from rulepack.lint import cli

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(cli.main(user_rules=find_user_rules()))
