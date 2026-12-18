"""Collects machine-measured test, coverage, and experiment metrics into docs/metrics.json.

Every published figure in README.md originates from executed code and is paired
with short, line-wrap-safe anchor phrases checked by tools/check_numbers.py.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = REPO_ROOT / "docs" / "experiments"
METRICS_PATH = REPO_ROOT / "docs" / "metrics.json"


def _run_step(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, cwd=REPO_ROOT, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect verified metrics into docs/metrics.json.")
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Read existing coverage.json instead of re-running tools/run_tests.py.",
    )
    args = parser.parse_args()

    if not args.skip_tests or not (REPO_ROOT / "coverage.json").is_file():
        _run_step([sys.executable, "tools/run_tests.py"])

    _run_step([sys.executable, "experiments/run_all.py"])

    cov = json.loads((REPO_ROOT / "coverage.json").read_text(encoding="utf-8"))
    exp1 = json.loads((EXP_DIR / "exp1_readiness_blindspot.json").read_text(encoding="utf-8"))
    exp2 = json.loads((EXP_DIR / "exp2_surge_grace_tradeoff.json").read_text(encoding="utf-8"))
    exp3 = json.loads((EXP_DIR / "exp3_resolution_floor.json").read_text(encoding="utf-8"))

    default_res = exp1["profiles"]["DEFAULT_UNSAFE"]
    tuned_res = exp1["profiles"]["K8S_TUNED_PRESTOP_PDB"]
    ecs_res = exp1["profiles"]["AWS_ECS_BLUE_GREEN_SURGE"]
    azure_res = exp1["profiles"]["AZURE_ACA_PARITY"]

    metrics = {
        "tests_total": int(cov["tests_total"]),
        "coverage_line_pct": round(float(cov["coverage_line_pct"]), 2),
        "default_readiness_probe_green_pct": round(
            float(default_res["readiness_probe_green_pct"]), 1
        ),
        "default_total_dropped": int(default_res["total_dropped_requests"]),
        "default_http_502": int(default_res["http_502_dropped"]),
        "default_http_503": int(default_res["http_503_dropped"]),
        "default_duration_s": int(default_res["rollout_duration_s"]),
        "tuned_total_dropped": int(tuned_res["total_dropped_requests"]),
        "tuned_duration_s": int(tuned_res["rollout_duration_s"]),
        "tuned_extra_duration_s": int(
            tuned_res["rollout_duration_s"] - default_res["rollout_duration_s"]
        ),
        "ecs_duration_s": int(ecs_res["rollout_duration_s"]),
        "ecs_extra_duration_s": int(
            ecs_res["rollout_duration_s"] - default_res["rollout_duration_s"]
        ),
        "azure_duration_s": int(azure_res["rollout_duration_s"]),
        "azure_extra_duration_s": int(
            azure_res["rollout_duration_s"] - default_res["rollout_duration_s"]
        ),
        "boundary_sigkill_502": int(exp2["boundary_off_by_one"]["http_502_dropped"]),
        "boundary_sigkilled_pods": int(exp2["boundary_off_by_one"]["sigkilled_pods"]),
        "resolution_trials": int(exp3["trials_run"]),
        "resolution_floor_pct": round(float(exp3["resolution_floor_1_over_n"]) * 100.0, 2),
        "resolution_upper_95_pct": round(float(exp3["upper_95_rule_of_three"]) * 100.0, 2),
        "trials_needed_0_1_pct": int(exp3["trials_needed_for_0_1_pct_at_95"]),
    }

    anchors = {
        "tests_total": ["{} tests"],
        "coverage_line_pct": ["{}% line coverage"],
        "default_readiness_probe_green_pct": ["{}% green"],
        "default_total_dropped": ["{} dropped payment requests", "{} total drops"],
        "default_http_502": ["{} HTTP 502"],
        "default_http_503": ["{} HTTP 503"],
        "default_duration_s": ["{}s rollout"],
        "tuned_total_dropped": ["{} dropped requests"],
        "tuned_duration_s": ["{}s total"],
        "tuned_extra_duration_s": ["+{}s slower", "+{} seconds"],
        "ecs_duration_s": ["ECS completes in {}s"],
        "ecs_extra_duration_s": ["+{}s over default"],
        "azure_duration_s": ["Azure Container Apps completes in {}s"],
        "azure_extra_duration_s": ["+{}s over default"],
        "boundary_sigkill_502": ["{} HTTP 502 resets"],
        "boundary_sigkilled_pods": ["{} pods SIGKILLed"],
        "resolution_trials": ["{} clean trials", "1 in {}"],
        "resolution_floor_pct": ["{}% (1 in"],
        "resolution_upper_95_pct": ["{}% upper bound"],
        "trials_needed_0_1_pct": ["{} clean rollouts"],
    }

    payload = {
        "metrics": metrics,
        "anchors": anchors,
        "checked_documents": [
            "README.md",
            "CHANGELOG.md",
            "docs/adr/ADR-001-fleet-drain-overlap-over-readiness-probes.md",
            "docs/adr/ADR-002-deterministic-discrete-second-model-over-live-cluster.md",
            "docs/adr/ADR-003-measurement-boundary-offline-drain-vs-iptables-alb-lag.md",
        ],
        "note": "Every value here is produced by running the test suite and experiments.",
    }
    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    METRICS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {METRICS_PATH.relative_to(REPO_ROOT).as_posix()} with {len(metrics)} metrics.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
