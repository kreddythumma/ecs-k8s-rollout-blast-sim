"""Pinned regression tests for the off-by-one grace-period overlap war story.

War story: setting terminationGracePeriodSeconds == preStop + inflight_drain
(18s == 10s + 8s) leaves 0s margin; kubelet SIGKILL fires on the exact boundary
second while final in-flight payment requests are flushing, causing HTTP 502 resets.
"""

from __future__ import annotations

import unittest
from dataclasses import replace

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.simulator import check_grace_budget, simulate_rollout


class TestWarStoryRegression(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_policy()
        self.base_tuned = self.policy.profiles["K8S_TUNED_PRESTOP_PDB"]

    def test_exact_boundary_prestop_plus_drain_equals_grace_is_flagged_unsafe(self) -> None:
        is_safe, margin = check_grace_budget(
            prestop_sleep_s=10,
            inflight_drain_s=8,
            termination_grace_s=18,
        )
        self.assertFalse(is_safe)
        self.assertEqual(margin, 0)

    def test_one_second_margin_above_prestop_plus_drain_is_flagged_safe(self) -> None:
        is_safe, margin = check_grace_budget(
            prestop_sleep_s=10,
            inflight_drain_s=8,
            termination_grace_s=19,
        )
        self.assertTrue(is_safe)
        self.assertEqual(margin, 1)

    def test_exact_18s_grace_boundary_triggers_sigkill_and_http_502_drops(self) -> None:
        boundary = replace(self.base_tuned, prestop_sleep_s=10, termination_grace_s=18)
        res = simulate_rollout(self.policy.workload, boundary, self.policy.sla)
        self.assertEqual(res.grace_margin_s, 0)
        self.assertEqual(res.sigkilled_pods, self.policy.workload.desired_replicas)
        self.assertGreater(res.http_502_dropped, 0)
        self.assertFalse(res.sla_passed)

    def test_19s_grace_eliminates_all_sigkill_502_drops_on_same_prestop(self) -> None:
        safe = replace(self.base_tuned, prestop_sleep_s=10, termination_grace_s=19)
        res = simulate_rollout(self.policy.workload, safe, self.policy.sla)
        self.assertEqual(res.grace_margin_s, 1)
        self.assertEqual(res.sigkilled_pods, 0)
        self.assertEqual(res.http_502_dropped, 0)
        self.assertTrue(res.sla_passed)

    def test_prestop_exceeding_grace_kills_pods_during_prestop_sleep(self) -> None:
        bad_prestop = replace(self.base_tuned, prestop_sleep_s=15, termination_grace_s=10)
        res = simulate_rollout(self.policy.workload, bad_prestop, self.policy.sla)
        self.assertLess(res.grace_margin_s, 0)
        self.assertEqual(res.sigkilled_pods, self.policy.workload.desired_replicas)
        self.assertGreater(res.http_502_dropped, 0)

    def test_prestop_equal_to_grace_kills_pods_before_sigterm_drain_starts(self) -> None:
        equal_prestop = replace(self.base_tuned, prestop_sleep_s=10, termination_grace_s=10)
        res = simulate_rollout(self.policy.workload, equal_prestop, self.policy.sla)
        self.assertEqual(res.sigkilled_pods, self.policy.workload.desired_replicas)
        self.assertGreater(res.http_502_dropped, 0)

    def test_zero_prestop_with_grace_equal_to_drain_still_sigkills_draining_pods(self) -> None:
        tight_drain = replace(self.base_tuned, prestop_sleep_s=0, termination_grace_s=8)
        res = simulate_rollout(self.policy.workload, tight_drain, self.policy.sla)
        self.assertEqual(res.grace_margin_s, 0)
        self.assertEqual(res.sigkilled_pods, self.policy.workload.desired_replicas)

    def test_negative_grace_margin_always_fails_zero_drop_sla(self) -> None:
        for grace_s in (12, 14, 16, 17, 18):
            prof = replace(self.base_tuned, prestop_sleep_s=10, termination_grace_s=grace_s)
            res = simulate_rollout(self.policy.workload, prof, self.policy.sla)
            self.assertGreater(res.sigkilled_pods, 0)
            self.assertFalse(res.sla_passed)

    def test_positive_grace_margins_from_19s_to_30s_all_yield_zero_sigkills(self) -> None:
        for grace_s in (19, 20, 25, 30):
            prof = replace(self.base_tuned, prestop_sleep_s=10, termination_grace_s=grace_s)
            res = simulate_rollout(self.policy.workload, prof, self.policy.sla)
            self.assertEqual(res.sigkilled_pods, 0)
            self.assertEqual(res.http_502_dropped, 0)

    def test_off_by_one_boundary_is_independent_of_max_surge_width(self) -> None:
        for surge in (1, 2, 3, 6):
            prof = replace(
                self.base_tuned,
                max_surge=surge,
                prestop_sleep_s=10,
                termination_grace_s=18,
            )
            res = simulate_rollout(self.policy.workload, prof, self.policy.sla)
            self.assertEqual(res.sigkilled_pods, self.policy.workload.desired_replicas)
            self.assertGreater(res.http_502_dropped, 0)
