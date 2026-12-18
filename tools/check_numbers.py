"""Verifies every published number in README.md against docs/metrics.json.

Matches anchored phrases directly inside README.md (never concatenated with
CHANGELOG.md or ADRs) so mutating a single figure in README.md fails the build.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = REPO_ROOT / "docs" / "metrics.json"
README_PATH = REPO_ROOT / "README.md"


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _format_variants(value: int | float) -> list[str]:
    if isinstance(value, int):
        variants = [str(value)]
        if value >= 1000:
            variants.append(f"{value:,}")
        return variants
    return [f"{value}", f"{value:.1f}", f"{value:.2f}"]


def main() -> int:
    if not METRICS_PATH.is_file():
        print("FAIL: docs/metrics.json is missing. Run tools/collect_metrics.py.", file=sys.stderr)
        return 1
    if not README_PATH.is_file():
        print("FAIL: README.md is missing.", file=sys.stderr)
        return 1

    payload = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    metrics: dict[str, int | float] = payload["metrics"]
    anchors: dict[str, list[str]] = payload["anchors"]
    checked_docs: list[str] = payload.get("checked_documents", [])

    failures: list[str] = []
    for doc_rel in checked_docs:
        if not (REPO_ROOT / doc_rel).is_file():
            failures.append(f"Checked document missing on disk: {doc_rel}")

    readme_norm = _normalize_whitespace(README_PATH.read_text(encoding="utf-8"))

    for key, value in metrics.items():
        patterns = anchors.get(key, [])
        if not patterns:
            failures.append(f"Metric '{key}' has no anchor phrases defined")
            continue
        matched = False
        for template in patterns:
            for rendered in _format_variants(value):
                phrase = template.format(rendered)
                if phrase in readme_norm:
                    matched = True
                    break
            if matched:
                break
        if not matched:
            failures.append(
                f"Metric '{key}'={value} not found in README.md via anchors {patterns}"
            )

    if failures:
        for item in failures:
            print(f"RECEIPTS FAIL: {item}", file=sys.stderr)
        return 1

    print(
        f"Receipts OK: {len(metrics)}/{len(metrics)} anchored metrics verified in README.md "
        f"and {len(checked_docs)} checked documents present."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
