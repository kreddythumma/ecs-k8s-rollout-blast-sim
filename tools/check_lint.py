"""Zero-dependency Python AST syntax and style linter (<= 100 chars per line).

Checks src/, tests/, experiments/, and tools/ for syntax errors, lines exceeding
100 characters, tabs, and trailing whitespace without requiring external ruff.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_DIRS = ("src", "tests", "experiments", "tools")
MAX_LINE_LENGTH = 100


def check_file(py_file: Path) -> list[str]:
    issues: list[str] = []
    rel = py_file.relative_to(REPO_ROOT).as_posix()
    text = py_file.read_text(encoding="utf-8")

    try:
        ast.parse(text, filename=rel)
    except SyntaxError as exc:
        issues.append(f"{rel}:{exc.lineno}: syntax error: {exc.msg}")
        return issues

    for idx, line in enumerate(text.splitlines(), start=1):
        if len(line) > MAX_LINE_LENGTH:
            issues.append(f"{rel}:{idx}: line length {len(line)} > {MAX_LINE_LENGTH}")
        if "\t" in line:
            issues.append(f"{rel}:{idx}: tab character found")
        if line.endswith(" "):
            issues.append(f"{rel}:{idx}: trailing whitespace")
    return issues


def main() -> int:
    all_issues: list[str] = []
    checked = 0
    for dirname in CHECK_DIRS:
        target = REPO_ROOT / dirname
        if not target.exists():
            continue
        for py_file in sorted(target.rglob("*.py")):
            checked += 1
            all_issues.extend(check_file(py_file))

    if all_issues:
        for issue in all_issues:
            print(f"LINT FAIL: {issue}", file=sys.stderr)
        return 1
    print(f"Lint OK: {checked} Python files checked (max line length {MAX_LINE_LENGTH}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
