"""Scannable CLI tables and JSON formatting for rollout diagnostics.

Keeps terminal presentation separate from simulation math so CLI output reads
clearly in five seconds while experiments consume structured dataclasses.
"""

from __future__ import annotations

from ecs_k8s_rollout_blast_sim.models import (
    ContractAuditResult,
    ResolutionFloorResult,
    RolloutResult,
)


def format_comparison_table(results: dict[str, RolloutResult]) -> str:
    """Render a side-by-side diagnostic comparison across rollout profiles."""
    default_dur = results["DEFAULT_UNSAFE"].rollout_duration_s if "DEFAULT_UNSAFE" in results else 0
    header = (
        f"{'PROFILE':<26} {'PROBE':>6} {'502':>6} {'503':>6} {'DROPS':>7} "
        f"{'DUR(s)':>7} {'DELTA':>7} {'PEAK':>5} {'SLA':>6}"
    )
    divider = "-" * len(header)
    lines = [header, divider]

    for name, res in results.items():
        delta = res.rollout_duration_s - default_dur
        delta_str = f"{delta:+d}s" if default_dur > 0 else "0s"
        sla_str = "PASS" if res.sla_passed else "FAIL"
        lines.append(
            f"{name:<26} {res.readiness_probe_green_pct:>5.1f}% "
            f"{res.http_502_dropped:>6d} {res.http_503_dropped:>6d} "
            f"{res.total_dropped_requests:>7d} {res.rollout_duration_s:>7d} "
            f"{delta_str:>7} {res.peak_concurrent_pods:>5d} {sla_str:>6}"
        )
    return "\n".join(lines)


def format_contract_audit_table(audits: list[ContractAuditResult]) -> str:
    """Render cross-platform contract parity findings."""
    header = (
        f"{'PLATFORM':<12} {'REPLICAS':>8} {'SURGE':>6} {'UNAVAIL':>8} "
        f"{'PRESTOP/DEREG':>14} {'GRACE':>6} {'MARGIN':>7} {'STATUS':>7}"
    )
    divider = "-" * len(header)
    lines = [header, divider]
    for item in audits:
        status = "PASS" if item.passed else "FAIL"
        lines.append(
            f"{item.platform:<12} {item.desired_replicas:>8d} {item.max_surge:>6d} "
            f"{item.max_unavailable:>8d} {item.prestop_or_deregistration_s:>13d}s "
            f"{item.termination_grace_s:>5d}s {item.grace_margin_s:>+6d}s {status:>7}"
        )
        for issue in item.issues:
            lines.append(f"  [!] {item.platform}: {issue}")
    return "\n".join(lines)


def format_resolution_floor(result: ResolutionFloorResult) -> str:
    """Render the honest 1/N resolution floor summary."""
    pct_floor = result.resolution_floor_1_over_n * 100.0
    pct_upper = result.upper_95_rule_of_three * 100.0
    return "\n".join(
        [
            f"Profile: {result.profile_name}",
            f"Clean trials: {result.clean_trials}/{result.trials_run} "
            f"(observed failure rate: {result.observed_failure_rate:.4f})",
            f"Honest 1/N resolution floor: {pct_floor:.2f}% (1 in {result.trials_run})",
            f"95% upper bound (rule of three): {pct_upper:.2f}%",
            f"Clean trials needed for <= 1.0% @ 95% confidence: "
            f"{result.trials_needed_for_1_pct_at_95}",
            f"Clean trials needed for <= 0.1% @ 95% confidence: "
            f"{result.trials_needed_for_0_1_pct_at_95}",
        ]
    )
