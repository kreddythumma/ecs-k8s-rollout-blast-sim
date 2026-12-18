"""Command-line interface for ecs-k8s-rollout-blast-sim.

Exit codes distinguish policy violations from runtime errors:
  0: Requested simulation or audit passed SLA / safety guardrails
  1: Invalid input, missing file, or configuration error
  2: Policy violation detected (dropped payment requests or unsafe contract)
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.contracts import audit_all_contracts
from ecs_k8s_rollout_blast_sim.models import ValidationError
from ecs_k8s_rollout_blast_sim.reporting import (
    format_comparison_table,
    format_contract_audit_table,
    format_resolution_floor,
)
from ecs_k8s_rollout_blast_sim.simulator import (
    compute_resolution_floor,
    run_all_profiles,
    simulate_rollout,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="rollout-blast-sim",
        description="Deterministic ECS, Kubernetes, and Azure Container Apps rollout simulator.",
    )
    parser.add_argument(
        "--policy",
        default=None,
        help="Path to policy JSON file (defaults to config/policy.json).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_compare = sub.add_parser("compare", help="Compare all configured rollout profiles.")
    p_compare.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_compare.add_argument(
        "--strict",
        action="store_true",
        help="Exit 2 if any compared profile fails SLA.",
    )

    p_sim = sub.add_parser("simulate", help="Simulate a single named rollout profile.")
    p_sim.add_argument("--profile", required=True, help="Profile name from policy.json.")
    p_sim.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_audit = sub.add_parser("audit-contracts", help="Audit K8s, ECS, and Azure manifests.")
    p_audit.add_argument("--contracts-dir", default=None, help="Directory holding contracts/.")
    p_audit.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_floor = sub.add_parser(
        "resolution-floor",
        help="Compute honest 1/N resolution floor over N seeded rollout trials.",
    )
    p_floor.add_argument(
        "--profile",
        default="K8S_TUNED_PRESTOP_PDB",
        help="Profile name to audit across seeded burst trials.",
    )
    p_floor.add_argument("--trials", type=int, default=40, help="Number of seeded trials.")
    p_floor.add_argument("--json", action="store_true", help="Emit JSON output.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a structured exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        policy = load_policy(args.policy)

        if args.command == "compare":
            results = run_all_profiles(policy)
            if args.json:
                payload = {k: v.to_summary_dict() for k, v in results.items()}
                print(json.dumps(payload, indent=2))
            else:
                print(format_comparison_table(results))
            if args.strict and any(not r.sla_passed for r in results.values()):
                return 2
            return 0

        if args.command == "simulate":
            if args.profile not in policy.profiles:
                valid = ", ".join(sorted(policy.profiles))
                raise ValidationError(f"Unknown profile '{args.profile}'. Valid: {valid}")
            res = simulate_rollout(policy.workload, policy.profiles[args.profile], policy.sla)
            if args.json:
                print(json.dumps(res.to_summary_dict(), indent=2))
            else:
                print(format_comparison_table({res.profile_name: res}))
            return 0 if res.sla_passed else 2

        if args.command == "audit-contracts":
            audits = audit_all_contracts(policy.workload, args.contracts_dir)
            if args.json:
                print(json.dumps([a.to_dict() for a in audits], indent=2))
            else:
                print(format_contract_audit_table(audits))
            return 0 if all(a.passed for a in audits) else 2

        if args.command == "resolution-floor":
            if args.profile not in policy.profiles:
                valid = ", ".join(sorted(policy.profiles))
                raise ValidationError(f"Unknown profile '{args.profile}'. Valid: {valid}")
            floor_res = compute_resolution_floor(
                policy.workload,
                policy.profiles[args.profile],
                policy.sla,
                trials=args.trials,
            )
            if args.json:
                print(json.dumps(floor_res.to_dict(), indent=2))
            else:
                print(format_resolution_floor(floor_res))
            return 0

    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
