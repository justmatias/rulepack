from __future__ import annotations

import ast
import sys
from pathlib import Path

BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.IfExp,
    ast.Assert,
    ast.match_case,
)


def cyclomatic_complexity(node: ast.AST) -> int:
    """1 plus every decision point below ``node``."""
    total = 1
    for child in ast.walk(node):
        if isinstance(child, BRANCH_NODES):
            total += 1
        elif isinstance(child, ast.BoolOp):
            total += len(child.values) - 1
        elif isinstance(child, ast.comprehension):
            total += len(child.ifs) + 1
    return total


def branch_count(node: ast.AST) -> int:
    """Control-flow branches below ``node`` (if/for/while/except/match arm)."""
    return sum(
        1
        for child in ast.walk(node)
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.match_case,
            ),
        )
    )


def parameter_count(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    args = node.args
    return (
        len(args.posonlyargs)
        + len(args.args)
        + len(args.kwonlyargs)
        + (1 if args.vararg else 0)
        + (1 if args.kwarg else 0)
    )


def local_count(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Distinct names bound in ``node``: stored names plus arguments."""
    names = {
        child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)
    }
    names |= {child.arg for child in ast.walk(node) if isinstance(child, ast.arg)}
    return len(names)


def rows(root: Path) -> list[tuple[int, int, int, int, str]]:
    """Complexity rows for every function under ``root``, most complex first."""
    found: list[tuple[int, int, int, int, str]] = []
    for path in sorted(root.rglob("*.py")):
        if "fixtures" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found.extend(
            (
                cyclomatic_complexity(node),
                branch_count(node),
                parameter_count(node),
                local_count(node),
                f"{path.as_posix()}:{node.lineno} {node.name}",
            )
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        )
    return sorted(found, reverse=True)


def main(argv: list[str]) -> int:
    """Print the baseline table for ``argv`` roots.

    Usage: ``python scripts/complexity_baseline.py rulepack tests``.
    """
    roots = [Path(arg) for arg in argv] or [Path("rulepack")]
    lines: list[str] = []
    for root in roots:
        found = rows(root)
        lines.extend((
            f"## {root} ({len(found)} functions)",
            "",
            "| CC | branches | params | locals | function |",
            "|---:|---:|---:|---:|---|",
        ))
        lines.extend(
            f"| {cc} | {branches} | {params} | {locals_} | `{location}` |"
            for cc, branches, params, locals_, location in found[:20]
        )
        lines.append("")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
