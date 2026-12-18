"""Property-named tests for the discrete-second rollout blast-radius simulator."""

from __future__ import annotations

import unittest
from dataclasses import replace

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.models import ValidationError
from ecs_k8s_rollout_blast_sim.simulator import (
    check_grace_budget,
    compute_resolution_floor,
    deterministic_demand_rps,
    run_all_profiles,
    simulate_rollout,
)


class TestSimulatorProperties(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_policy()

    def test_green_readiness_probe_hides_dropped_requests_under_default_unsafe(self) -> None:
        res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
        )
        self.assertEqual(res.readiness_probe_green_pct, 100.0)
        self.assertGreater(res.http_502_dropped, 0)
        self.assertGreater(res.http_503_dropped, 0)
        self.assertGreater(res.total_dropped_requests, 0)
        self.assertFalse(res.sla_passed)

    def test_tuned_k8s_prestop_pdb_achieves_zero_dropped_payment_requests(self) -> None:
        res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        self.assertEqual(res.http_502_dropped, 0)
        self.assertEqual(res.http_503_dropped, 0)
        self.assertEqual(res.total_dropped_requests, 0)
        self.assertEqual(res.pdb_violation_seconds, 0)
        self.assertTrue(res.sla_passed)

    def test_zero_drop_k8s_rollout_pays_measurable_extra_duration_over_default(self) -> None:
        default_res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
        )
        tuned_res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        self.assertGreater(tuned_res.rollout_duration_s, default_res.rollout_duration_s)

    def test_ecs_blue_green_surge_achieves_zero_drops_faster_than_k8s_surge_2(self) -> None:
        tuned = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        ecs = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["AWS_ECS_BLUE_GREEN_SURGE"],
            self.policy.sla,
        )
        self.assertEqual(ecs.total_dropped_requests, 0)
        self.assertLess(ecs.rollout_duration_s, tuned.rollout_duration_s)

    def test_azure_aca_parity_achieves_zero_drops_between_ecs_and_k8s_durations(self) -> None:
        tuned = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        ecs = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["AWS_ECS_BLUE_GREEN_SURGE"],
            self.policy.sla,
        )
        azure = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["AZURE_ACA_PARITY"],
            self.policy.sla,
        )
        self.assertEqual(azure.total_dropped_requests, 0)
        self.assertGreater(azure.rollout_duration_s, ecs.rollout_duration_s)
        self.assertLess(azure.rollout_duration_s, tuned.rollout_duration_s)

    def test_simulation_is_strictly_deterministic_across_repeated_runs(self) -> None:
        first = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
        )
        second = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
        )
        self.assertEqual(first.to_summary_dict(), second.to_summary_dict())
        self.assertEqual(len(first.snapshots), len(second.snapshots))

    def test_deterministic_demand_returns_zero_when_baseline_and_burst_zero(self) -> None:
        quiet = replace(self.policy.workload, baseline_rps=0, burst_rps=0)
        self.assertEqual(deterministic_demand_rps(quiet, 0), 0)
        self.assertEqual(deterministic_demand_rps(quiet, 15), 0)

    def test_deterministic_demand_increases_during_burst_window(self) -> None:
        base_sec = deterministic_demand_rps(self.policy.workload, 0)
        burst_sec = deterministic_demand_rps(
            self.policy.workload, self.policy.workload.burst_start_s
        )
        self.assertGreater(burst_sec, base_sec)

    def test_zero_traffic_rollout_drops_zero_requests_even_on_default_unsafe(self) -> None:
        quiet = replace(self.policy.workload, baseline_rps=0, burst_rps=0)
        res = simulate_rollout(quiet, self.policy.profiles["DEFAULT_UNSAFE"], self.policy.sla)
        self.assertEqual(res.total_dropped_requests, 0)
        self.assertEqual(res.total_offered_requests, 0)

    def test_default_unsafe_violates_pdb_minimum_available_replicas(self) -> None:
        res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
        )
        self.assertLess(res.min_healthy_pods, self.policy.sla.min_pdb_available_replicas)
        self.assertGreater(res.pdb_violation_seconds, 0)

    def test_tuned_profile_maintains_full_desired_ready_replicas_throughout_rollout(self) -> None:
        res = simulate_rollout(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        self.assertEqual(res.min_healthy_pods, self.policy.workload.desired_replicas)

    def test_run_all_profiles_executes_every_profile_in_policy(self) -> None:
        all_res = run_all_profiles(self.policy)
        self.assertEqual(len(all_res), len(self.policy.profiles))
        for name, res in all_res.items():
            self.assertEqual(res.profile_name, name)

    def test_final_snapshot_converges_to_all_new_ready_and_zero_old_pods(self) -> None:
        for res in run_all_profiles(self.policy).values():
            final = res.snapshots[-1]
            self.assertEqual(final.new_ready, self.policy.workload.desired_replicas)
            self.assertEqual(final.old_ready, 0)
            self.assertEqual(final.warming, 0)
            self.assertEqual(final.prestop_draining, 0)
            self.assertEqual(final.sigterm_draining, 0)

    def test_prestop_shorter_than_endpoint_lag_causes_http_502_drops(self) -> None:
        short_prestop = replace(
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            prestop_sleep_s=2,
        )
        res = simulate_rollout(self.policy.workload, short_prestop, self.policy.sla)
        self.assertGreater(res.http_502_dropped, 0)

    def test_prestop_equal_to_endpoint_lag_eliminates_stale_routing_502(self) -> None:
        exact_prestop = replace(
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            prestop_sleep_s=self.policy.workload.endpoint_removal_lag_s,
            termination_grace_s=30,
        )
        res = simulate_rollout(self.policy.workload, exact_prestop, self.policy.sla)
        self.assertEqual(res.http_502_dropped, 0)

    def test_higher_burst_above_fleet_capacity_produces_http_503_saturation(self) -> None:
        overloaded = replace(self.policy.workload, burst_rps=1200)
        res = simulate_rollout(
            overloaded,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
        )
        self.assertGreater(res.http_503_dropped, 0)
        self.assertEqual(res.max_pool_saturation_pct, 100.0)

    def test_check_grace_budget_rejects_negative_inputs(self) -> None:
        with self.assertRaises(ValidationError):
            check_grace_budget(-1, 8, 30)
        with self.assertRaises(ValidationError):
            check_grace_budget(10, -1, 30)
        with self.assertRaises(ValidationError):
            check_grace_budget(10, 8, 0)

    def test_resolution_floor_rejects_zero_trials(self) -> None:
        with self.assertRaises(ValidationError):
            compute_resolution_floor(
                self.policy.workload,
                self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
                self.policy.sla,
                trials=0,
            )

    def test_resolution_floor_computes_honest_one_over_n_and_rule_of_three(self) -> None:
        floor_res = compute_resolution_floor(
            self.policy.workload,
            self.policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            self.policy.sla,
            trials=40,
        )
        self.assertEqual(floor_res.clean_trials, 40)
        self.assertEqual(floor_res.observed_failure_rate, 0.0)
        self.assertAlmostEqual(floor_res.resolution_floor_1_over_n, 0.025, places=4)
        self.assertAlmostEqual(floor_res.upper_95_rule_of_three, 0.075, places=4)
        self.assertEqual(floor_res.trials_needed_for_1_pct_at_95, 299)
        self.assertEqual(floor_res.trials_needed_for_0_1_pct_at_95, 2995)

    def test_resolution_floor_detects_failures_on_default_unsafe_profile(self) -> None:
        floor_res = compute_resolution_floor(
            self.policy.workload,
            self.policy.profiles["DEFAULT_UNSAFE"],
            self.policy.sla,
            trials=5,
        )
        self.assertEqual(floor_res.clean_trials, 0)
        self.assertEqual(floor_res.observed_failure_rate, 1.0)
