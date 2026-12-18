"""Deterministic experiment runner producing docs/experiments/*.json.

Executes all three portfolio experiments from committed config/policy.json and
contracts/ manifests:
  1. exp1_readiness_blindspot.json: green per-pod readiness probes hiding drops
  2. exp2_surge_grace_tradeoff.json: surge/grace sweep + off-by-one boundary + parity
  3. exp3_resolution_floor.json: honest 1/N resolution floor over seeded burst trials
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ecs_k8s_rollout_blast_sim.config import load_policy  # noqa: E402
from ecs_k8s_rollout_blast_sim.contracts import audit_all_contracts  # noqa: E402
from ecs_k8s_rollout_blast_sim.models import RolloutProfile  # noqa: E402
from ecs_k8s_rollout_blast_sim.simulator import (  # noqa: E402
    compute_resolution_floor,
    run_all_profiles,
    simulate_rollout,
)

OUT_DIR = REPO_ROOT / "docs" / "experiments"


def run_exp1() -> dict:
    policy = load_policy()
    results = run_all_profiles(policy)
    default_dur = results["DEFAULT_UNSAFE"].rollout_duration_s
    profiles_out = {}
    for name, res in results.items():
        summary = res.to_summary_dict()
        summary["extra_rollout_s_vs_default"] = res.rollout_duration_s - default_dur
        profiles_out[name] = summary
    return {
        "experiment": "exp1_readiness_blindspot",
        "service_name": policy.service_name,
        "desired_replicas": policy.workload.desired_replicas,
        "profiles": profiles_out,
    }


def run_exp2() -> dict:
    policy = load_policy()
    sweep_rows = []
    for max_surge in (1, 2, 3, 6):
        for prestop_s in (0, 6, 10, 15):
            for grace_s in (10, 18, 30):
                prof = RolloutProfile(
                    name=f"S{max_surge}_P{prestop_s}_G{grace_s}",
                    platform="kubernetes",
                    description="Grid sweep configuration",
                    max_surge=max_surge,
                    max_unavailable=0,
                    min_healthy_replicas=policy.workload.desired_replicas,
                    prestop_sleep_s=prestop_s,
                    termination_grace_s=grace_s,
                    batch_pause_s=3,
                    pdb_min_available=5,
                )
                res = simulate_rollout(policy.workload, prof, policy.sla)
                sweep_rows.append(
                    {
                        "config": prof.name,
                        "max_surge": max_surge,
                        "prestop_sleep_s": prestop_s,
                        "termination_grace_s": grace_s,
                        "grace_margin_s": res.grace_margin_s,
                        "http_502_dropped": res.http_502_dropped,
                        "http_503_dropped": res.http_503_dropped,
                        "total_dropped_requests": res.total_dropped_requests,
                        "sigkilled_pods": res.sigkilled_pods,
                        "rollout_duration_s": res.rollout_duration_s,
                        "sla_passed": res.sla_passed,
                    }
                )

    # Exact war-story boundary: preStop (10s) + inflight_drain (8s) == grace (18s), margin = 0s
    boundary_profile = RolloutProfile(
        name="BOUNDARY_OFF_BY_ONE_18S",
        platform="kubernetes",
        description="preStop(10s) + drain(8s) == terminationGracePeriodSeconds(18s)",
        max_surge=2,
        max_unavailable=0,
        min_healthy_replicas=policy.workload.desired_replicas,
        prestop_sleep_s=10,
        termination_grace_s=18,
        batch_pause_s=4,
        pdb_min_available=5,
    )
    boundary_res = simulate_rollout(policy.workload, boundary_profile, policy.sla)

    audits = audit_all_contracts(policy.workload)
    return {
        "experiment": "exp2_surge_grace_tradeoff",
        "sweep": sweep_rows,
        "boundary_off_by_one": boundary_res.to_summary_dict(),
        "platform_contract_parity": [a.to_dict() for a in audits],
    }


def run_exp3() -> dict:
    policy = load_policy()
    tuned = policy.profiles["K8S_TUNED_PRESTOP_PDB"]
    floor_res = compute_resolution_floor(policy.workload, tuned, policy.sla, trials=40)
    payload = floor_res.to_dict()
    payload["experiment"] = "exp3_resolution_floor"
    return payload


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    exp1 = run_exp1()
    exp2 = run_exp2()
    exp3 = run_exp3()

    (OUT_DIR / "exp1_readiness_blindspot.json").write_text(
        json.dumps(exp1, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "exp2_surge_grace_tradeoff.json").write_text(
        json.dumps(exp2, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "exp3_resolution_floor.json").write_text(
        json.dumps(exp3, indent=2) + "\n", encoding="utf-8"
    )

    print("Experiment 1 (Readiness Blindspot):")
    for name, row in exp1["profiles"].items():
        print(
            f"  {name:<26} probe={row['readiness_probe_green_pct']}% "
            f"drops={row['total_dropped_requests']} "
            f"dur={row['rollout_duration_s']}s ({row['extra_rollout_s_vs_default']:+d}s)"
        )
    print(
        f"Experiment 2 (Boundary off-by-one 18s grace): "
        f"502={exp2['boundary_off_by_one']['http_502_dropped']} "
        f"sigkilled={exp2['boundary_off_by_one']['sigkilled_pods']}"
    )
    print(
        f"Experiment 3 (Resolution Floor): "
        f"{exp3['clean_trials']}/{exp3['trials_run']} clean, "
        f"1/N={exp3['resolution_floor_1_over_n']*100:.2f}%, "
        f"need {exp3['trials_needed_for_0_1_pct_at_95']} for 0.1%@95%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
