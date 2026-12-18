import argparse
import sys
from importlib import metadata


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="rulepack version", description="Print the installed Rulepack version."
    )
    parser.parse_args(argv)
    sys.stdout.write(f"rulepack {metadata.version('rulepack')}\n")
    return 0
