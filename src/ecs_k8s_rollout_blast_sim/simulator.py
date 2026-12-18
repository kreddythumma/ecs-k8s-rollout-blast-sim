"""Deterministic discrete-second fleet rollout blast-radius simulator.

Models single-pod readiness probes alongside fleet-level surge warmup, preStop
endpoint-removal overlap, HikariCP connection-pool saturation, and kubelet
terminationGracePeriodSeconds SIGKILL truncation so rollout safety and rollout
duration are measured on the same clock.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

from ecs_k8s_rollout_blast_sim.models import (
    PolicyConfig,
    ResolutionFloorResult,
    RolloutProfile,
    RolloutResult,
    SecondSnapshot,
    SlaThresholds,
    ValidationError,
    WorkloadSpec,
)

MAX_SIMULATION_SECONDS = 600


@dataclass
class _PodState:
    version: str
    state: str
    state_age_s: int = 0
    term_elapsed_s: int = 0
    inflight_requests: int = 0


def check_grace_budget(
    prestop_sleep_s: int,
    inflight_drain_s: int,
    termination_grace_s: int,
) -> tuple[bool, int]:
    """Verify strict grace headroom: preStop + inflight drain < terminationGracePeriodSeconds.

    Returns (is_safe, margin_seconds). A margin of 0s is unsafe because kubelet's
    SIGKILL boundary coincides with the final second of in-flight payment flush.
    """
    if prestop_sleep_s < 0 or inflight_drain_s < 0 or termination_grace_s < 1:
        raise ValidationError("Grace budget inputs must be non-negative (grace >= 1)")
    margin_s = termination_grace_s - (prestop_sleep_s + inflight_drain_s)
    return margin_s >= 1, margin_s


def deterministic_demand_rps(workload: WorkloadSpec, second: int) -> int:
    """Compute repeatable per-second traffic demand with keyed SHA-256 micro-jitter."""
    in_burst = (
        workload.burst_start_s <= second < workload.burst_start_s + workload.burst_duration_s
    )
    base = workload.burst_rps if in_burst else workload.baseline_rps
    if base == 0:
        return 0
    digest = hashlib.sha256(f"{workload.seed}:{second}".encode("utf-8")).digest()
    jitter = (int.from_bytes(digest[:2], "big") % 17) - 8
    return max(0, base + jitter)


def _warmup_ready_seconds(workload: WorkloadSpec) -> int:
    return (
        workload.startup_warmup_s
        + (workload.readiness_success_threshold - 1) * workload.readiness_probe_period_s
    )


def simulate_rollout(
    workload: WorkloadSpec,
    profile: RolloutProfile,
    sla: SlaThresholds,
) -> RolloutResult:
    """Run a deterministic second-by-second rollout simulation for one profile."""
    workload.validate()
    profile.validate(workload.desired_replicas)
    sla.validate()

    ready_threshold_s = _warmup_ready_seconds(workload)
    _, grace_margin_s = check_grace_budget(
        profile.prestop_sleep_s,
        workload.inflight_drain_s,
        profile.termination_grace_s,
    )

    pods: list[_PodState] = [
        _PodState(version="old", state="READY") for _ in range(workload.desired_replicas)
    ]
    new_created = 0
    last_term_second = -10_000
    prev_per_pod_rps = float(workload.baseline_rps) / float(workload.desired_replicas)

    snapshots: list[SecondSnapshot] = []
    total_502 = 0
    total_503 = 0
    total_offered = 0
    total_sigkilled = 0
    min_healthy = workload.desired_replicas
    peak_concurrent = workload.desired_replicas
    max_pool_sat = 0.0
    pdb_violation_s = 0
    rollout_duration_s = MAX_SIMULATION_SECONDS

    for sec in range(MAX_SIMULATION_SECONDS):
        sigkilled_this_sec = 0
        sigkill_502 = 0

        if sec > 0:
            for pod in pods:
                if pod.state == "WARMING":
                    pod.state_age_s += 1
                    if pod.state_age_s >= ready_threshold_s:
                        pod.state = "READY"
                        pod.state_age_s = 0
                elif pod.state == "PRESTOP":
                    pod.term_elapsed_s += 1
                    if pod.term_elapsed_s >= profile.termination_grace_s:
                        sigkilled_this_sec += 1
                        sigkill_502 += max(1, pod.inflight_requests)
                        pod.inflight_requests = 0
                        pod.state = "DONE"
                    elif pod.term_elapsed_s >= profile.prestop_sleep_s:
                        pod.state = "DRAINING"
                        pod.state_age_s = 0
                elif pod.state == "DRAINING":
                    pod.term_elapsed_s += 1
                    pod.state_age_s += 1
                    # Boundary invariant: kubelet SIGKILL at term_elapsed_s == grace truncates
                    # final in-flight requests even if state_age_s reached inflight_drain_s.
                    if pod.term_elapsed_s >= profile.termination_grace_s:
                        sigkilled_this_sec += 1
                        sigkill_502 += max(1, pod.inflight_requests)
                        pod.inflight_requests = 0
                        pod.state = "DONE"
                    elif pod.state_age_s >= workload.inflight_drain_s:
                        pod.inflight_requests = 0
                        pod.state = "DONE"
                    else:
                        remaining_ratio = max(
                            0.1,
                            1.0 - (pod.state_age_s / max(1, workload.inflight_drain_s)),
                        )
                        pod.inflight_requests = max(
                            1,
                            int(round(pod.inflight_requests * remaining_ratio)),
                        )

        non_terminating = sum(1 for p in pods if p.state in ("READY", "WARMING"))
        max_non_term = workload.desired_replicas + profile.max_surge
        while new_created < workload.desired_replicas and non_terminating < max_non_term:
            pods.append(_PodState(version="new", state="WARMING", state_age_s=0))
            new_created += 1
            non_terminating += 1

        old_ready_pods = [p for p in pods if p.version == "old" and p.state == "READY"]
        total_ready_now = sum(1 for p in pods if p.state == "READY")
        min_allowed_ready = max(
            workload.desired_replicas - profile.max_unavailable,
            profile.pdb_min_available,
        )
        can_terminate = max(0, total_ready_now - min_allowed_ready)
        pause_elapsed = (sec - last_term_second) >= profile.batch_pause_s

        if old_ready_pods and can_terminate > 0 and pause_elapsed:
            to_terminate = old_ready_pods[:can_terminate]
            inflight_seed = max(
                1,
                int(round(prev_per_pod_rps * (workload.avg_request_latency_ms / 1000.0))),
            )
            for pod in to_terminate:
                pod.term_elapsed_s = 0
                pod.state_age_s = 0
                pod.inflight_requests = inflight_seed
                pod.state = "PRESTOP" if profile.prestop_sleep_s > 0 else "DRAINING"
            last_term_second = sec

        old_ready = sum(1 for p in pods if p.version == "old" and p.state == "READY")
        new_ready = sum(1 for p in pods if p.version == "new" and p.state == "READY")
        warming = sum(1 for p in pods if p.state == "WARMING")
        prestop_draining = sum(1 for p in pods if p.state == "PRESTOP")
        sigterm_draining = sum(1 for p in pods if p.state == "DRAINING")
        stale_draining = sum(
            1
            for p in pods
            if p.state == "DRAINING" and p.term_elapsed_s < workload.endpoint_removal_lag_s
        )

        demand_rps = deterministic_demand_rps(workload, sec)
        total_offered += demand_rps

        healthy_accepting = old_ready + new_ready + prestop_draining
        routed_pool = healthy_accepting + stale_draining

        if routed_pool == 0:
            stale_502 = 0
            http_503 = demand_rps
            served_rps = 0
            pool_sat_pct = 100.0 if demand_rps > 0 else 0.0
        else:
            stale_502 = int(round(demand_rps * (stale_draining / routed_pool)))
            remaining_demand = max(0, demand_rps - stale_502)
            fleet_capacity = healthy_accepting * workload.pod_capacity_rps
            http_503 = max(0, remaining_demand - fleet_capacity)
            served_rps = remaining_demand - http_503
            total_pool_slots = max(1, healthy_accepting * workload.pool_connections_per_pod)
            active_conns = served_rps * (workload.avg_request_latency_ms / 1000.0)
            pool_sat_pct = round(min(100.0, (active_conns / total_pool_slots) * 100.0), 2)
            if healthy_accepting > 0:
                prev_per_pod_rps = served_rps / healthy_accepting

        http_502 = stale_502 + sigkill_502
        total_502 += http_502
        total_503 += http_503
        total_sigkilled += sigkilled_this_sec

        active_ready = old_ready + new_ready
        readiness_green_pct = 100.0 if active_ready > 0 else 0.0
        min_healthy = min(min_healthy, active_ready)
        concurrent_alive = sum(1 for p in pods if p.state != "DONE")
        peak_concurrent = max(peak_concurrent, concurrent_alive)
        max_pool_sat = max(max_pool_sat, pool_sat_pct)

        if active_ready < sla.min_pdb_available_replicas:
            pdb_violation_s += 1

        snapshots.append(
            SecondSnapshot(
                second=sec,
                demand_rps=demand_rps,
                old_ready=old_ready,
                new_ready=new_ready,
                warming=warming,
                prestop_draining=prestop_draining,
                sigterm_draining=sigterm_draining,
                sigkilled_this_sec=sigkilled_this_sec,
                http_502_dropped=http_502,
                http_503_dropped=http_503,
                pool_saturation_pct=pool_sat_pct,
                readiness_probe_green_pct=readiness_green_pct,
            )
        )

        if (
            new_ready == workload.desired_replicas
            and old_ready == 0
            and warming == 0
            and prestop_draining == 0
            and sigterm_draining == 0
        ):
            rollout_duration_s = sec
            break

    total_dropped = total_502 + total_503
    sla_passed = (
        total_dropped <= sla.max_dropped_requests
        and max_pool_sat <= sla.max_pool_saturation_pct
        and pdb_violation_s == 0
    )

    avg_probe_green = round(
        sum(s.readiness_probe_green_pct for s in snapshots) / max(1, len(snapshots)),
        1,
    )
    return RolloutResult(
        profile_name=profile.name,
        platform=profile.platform,
        rollout_duration_s=rollout_duration_s,
        http_502_dropped=total_502,
        http_503_dropped=total_503,
        total_dropped_requests=total_dropped,
        total_offered_requests=total_offered,
        sigkilled_pods=total_sigkilled,
        min_healthy_pods=min_healthy,
        peak_concurrent_pods=peak_concurrent,
        max_pool_saturation_pct=round(max_pool_sat, 2),
        readiness_probe_green_pct=avg_probe_green,
        pdb_violation_seconds=pdb_violation_s,
        grace_margin_s=grace_margin_s,
        sla_passed=sla_passed,
        snapshots=tuple(snapshots),
    )


def run_all_profiles(policy: PolicyConfig) -> dict[str, RolloutResult]:
    """Run all configured rollout profiles against the policy workload and SLA."""
    return {
        name: simulate_rollout(policy.workload, profile, policy.sla)
        for name, profile in policy.profiles.items()
    }


def compute_resolution_floor(
    workload: WorkloadSpec,
    profile: RolloutProfile,
    sla: SlaThresholds,
    trials: int = 40,
) -> ResolutionFloorResult:
    """Measure clean-rollout trials and compute honest 1/N and 95% upper bounds."""
    if trials < 1:
        raise ValidationError("trials must be >= 1")

    clean_trials = 0
    for idx in range(trials):
        trial_workload = WorkloadSpec(
            desired_replicas=workload.desired_replicas,
            baseline_rps=workload.baseline_rps,
            burst_rps=workload.burst_rps,
            burst_start_s=(workload.burst_start_s + idx * 3) % 35,
            burst_duration_s=workload.burst_duration_s,
            pod_capacity_rps=workload.pod_capacity_rps,
            pool_connections_per_pod=workload.pool_connections_per_pod,
            avg_request_latency_ms=workload.avg_request_latency_ms,
            inflight_drain_s=workload.inflight_drain_s,
            endpoint_removal_lag_s=workload.endpoint_removal_lag_s,
            startup_warmup_s=workload.startup_warmup_s,
            readiness_probe_period_s=workload.readiness_probe_period_s,
            readiness_success_threshold=workload.readiness_success_threshold,
            seed=workload.seed + idx * 97,
        )
        res = simulate_rollout(trial_workload, profile, sla)
        if res.total_dropped_requests == 0 and res.pdb_violation_seconds == 0:
            clean_trials += 1

    observed_fail = (trials - clean_trials) / float(trials)
    floor_1_over_n = round(1.0 / float(trials), 4)
    upper_95 = round(min(1.0, 3.0 / float(trials)), 4)
    trials_1_pct = int(math.ceil(math.log(0.05) / math.log(1.0 - 0.01)))
    trials_0_1_pct = int(math.ceil(math.log(0.05) / math.log(1.0 - 0.001)))

    return ResolutionFloorResult(
        profile_name=profile.name,
        trials_run=trials,
        clean_trials=clean_trials,
        observed_failure_rate=round(observed_fail, 4),
        resolution_floor_1_over_n=floor_1_over_n,
        upper_95_rule_of_three=upper_95,
        trials_needed_for_1_pct_at_95=trials_1_pct,
        trials_needed_for_0_1_pct_at_95=trials_0_1_pct,
    )
