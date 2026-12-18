"""Zero-dependency unittest runner with AST-backed stdlib trace line coverage.

Executes unittest discovery inside trace.Trace.runfunc so import-time definitions
and executed statements under src/ are counted accurately without pytest-cov.
Writes junit.xml and coverage.json for collect_metrics.py and CI.
"""

from __future__ import annotations

import ast
import json
import sys
import trace
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
TESTS_DIR = REPO_ROOT / "tests"
MIN_COVERAGE_PCT = 95.0


def _executable_lines(py_file: Path) -> set[int]:
    source = py_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_file))
    lines: set[int] = set()
    docstring_lines: set[int] = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                doc_node = node.body[0]
                for ln in range(doc_node.lineno, (doc_node.end_lineno or doc_node.lineno) + 1):
                    docstring_lines.add(ln)

    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if isinstance(node, ast.Expr) and node.lineno in docstring_lines:
                continue
            if (
                isinstance(node, ast.If)
                and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Name)
                and node.test.left.id == "__name__"
            ):
                continue
            lines.add(node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            lines.add(node.lineno)

    return lines


def _write_junit(result: unittest.TestResult, tests_run: int, out_path: Path) -> None:
    suite = ET.Element(
        "testsuite",
        name="ecs-k8s-rollout-blast-sim",
        tests=str(tests_run),
        failures=str(len(result.failures)),
        errors=str(len(result.errors)),
        skipped=str(len(result.skipped)),
    )
    for test_case, trace_text in result.failures:
        tc = ET.SubElement(suite, "testcase", name=str(test_case))
        fail = ET.SubElement(tc, "failure")
        fail.text = trace_text
    for test_case, trace_text in result.errors:
        tc = ET.SubElement(suite, "testcase", name=str(test_case))
        err = ET.SubElement(tc, "error")
        err.text = trace_text
    ET.ElementTree(suite).write(out_path, encoding="utf-8", xml_declaration=True)


def main() -> int:
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    tracer = trace.Trace(count=True, trace=False)

    def _run_suite() -> unittest.TestResult:
        loader = unittest.TestLoader()
        suite = loader.discover(str(TESTS_DIR), pattern="test_*.py")
        runner = unittest.TextTestRunner(verbosity=1)
        return runner.run(suite)

    result = tracer.runfunc(_run_suite)
    counts = tracer.results().counts

    executed_by_file: dict[Path, set[int]] = {}
    for (filename, lineno), hit_count in counts.items():
        if hit_count > 0:
            resolved = Path(filename).resolve()
            executed_by_file.setdefault(resolved, set()).add(lineno)

    file_stats: dict[str, dict[str, int | float]] = {}
    total_exec = 0
    total_hit = 0

    for py_file in sorted(SRC_DIR.rglob("*.py")):
        if py_file.name == "__main__.py":
            continue
        resolved = py_file.resolve()
        exec_lines = _executable_lines(resolved)
        hit_lines = exec_lines & executed_by_file.get(resolved, set())
        rel = str(py_file.relative_to(REPO_ROOT).as_posix())
        pct = round((len(hit_lines) / max(1, len(exec_lines))) * 100.0, 2)
        file_stats[rel] = {
            "executable_lines": len(exec_lines),
            "covered_lines": len(hit_lines),
            "line_coverage_pct": pct,
        }
        total_exec += len(exec_lines)
        total_hit += len(hit_lines)

    overall_pct = round((total_hit / max(1, total_exec)) * 100.0, 2)

    _write_junit(result, result.testsRun, REPO_ROOT / "junit.xml")
    coverage_payload = {
        "tests_total": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "executable_lines": total_exec,
        "covered_lines": total_hit,
        "coverage_line_pct": overall_pct,
        "files": file_stats,
    }
    (REPO_ROOT / "coverage.json").write_text(
        json.dumps(coverage_payload, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"Tests: {result.testsRun} run, {len(result.failures)} failed, "
        f"{len(result.errors)} errors | Line coverage: {overall_pct:.2f}% "
        f"({total_hit}/{total_exec})"
    )
    if not result.wasSuccessful():
        return 1
    if overall_pct < MIN_COVERAGE_PCT:
        print(
            f"FAIL: Line coverage {overall_pct:.2f}% is below minimum {MIN_COVERAGE_PCT:.1f}%",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
