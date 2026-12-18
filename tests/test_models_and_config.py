"""Property-named tests for domain models, boundary validation, and policy loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.models import (
    RolloutProfile,
    SecondSnapshot,
    SlaThresholds,
    ValidationError,
    WorkloadSpec,
)


def _valid_workload() -> WorkloadSpec:
    return load_policy().workload


def _valid_profile() -> RolloutProfile:
    return load_policy().profiles["K8S_TUNED_PRESTOP_PDB"]


class TestModelsAndConfig(unittest.TestCase):
    def test_default_policy_loads_all_four_canonical_profiles(self) -> None:
        policy = load_policy()
        self.assertEqual(policy.service_name, "payment-ledger-service")
        self.assertEqual(
            set(policy.profiles.keys()),
            {
                "DEFAULT_UNSAFE",
                "K8S_TUNED_PRESTOP_PDB",
                "AWS_ECS_BLUE_GREEN_SURGE",
                "AZURE_ACA_PARITY",
            },
        )

    def test_workload_rejects_zero_desired_replicas(self) -> None:
        w = replace(_valid_workload(), desired_replicas=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_baseline_rps(self) -> None:
        w = replace(_valid_workload(), baseline_rps=-1)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_burst_rps(self) -> None:
        w = replace(_valid_workload(), burst_rps=-5)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_burst_start(self) -> None:
        w = replace(_valid_workload(), burst_start_s=-1)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_burst_duration(self) -> None:
        w = replace(_valid_workload(), burst_duration_s=-2)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_zero_pod_capacity(self) -> None:
        w = replace(_valid_workload(), pod_capacity_rps=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_zero_pool_connections(self) -> None:
        w = replace(_valid_workload(), pool_connections_per_pod=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_zero_request_latency(self) -> None:
        w = replace(_valid_workload(), avg_request_latency_ms=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_inflight_drain(self) -> None:
        w = replace(_valid_workload(), inflight_drain_s=-1)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_negative_endpoint_lag(self) -> None:
        w = replace(_valid_workload(), endpoint_removal_lag_s=-1)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_zero_startup_warmup(self) -> None:
        w = replace(_valid_workload(), startup_warmup_s=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_workload_rejects_zero_readiness_probe_period(self) -> None:
        w = replace(_valid_workload(), readiness_probe_period_s=0)
        with self.assertRaises(ValidationError):
            w.validate()

    def test_profile_rejects_blank_name(self) -> None:
        p = replace(_valid_profile(), name="   ")
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_negative_max_surge(self) -> None:
        p = replace(_valid_profile(), max_surge=-1)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_both_surge_and_unavailable_zero(self) -> None:
        p = replace(_valid_profile(), max_surge=0, max_unavailable=0)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_max_unavailable_equal_to_desired_replicas(self) -> None:
        p = replace(_valid_profile(), max_unavailable=6)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_min_healthy_above_desired(self) -> None:
        p = replace(_valid_profile(), min_healthy_replicas=7)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_zero_termination_grace(self) -> None:
        p = replace(_valid_profile(), termination_grace_s=0)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_negative_batch_pause(self) -> None:
        p = replace(_valid_profile(), batch_pause_s=-1)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_profile_rejects_pdb_above_desired_replicas(self) -> None:
        p = replace(_valid_profile(), pdb_min_available=7)
        with self.assertRaises(ValidationError):
            p.validate(6)

    def test_sla_rejects_negative_max_dropped_requests(self) -> None:
        with self.assertRaises(ValidationError):
            SlaThresholds(-1, 95.0, 5).validate()

    def test_sla_rejects_saturation_above_100_percent(self) -> None:
        with self.assertRaises(ValidationError):
            SlaThresholds(0, 101.0, 5).validate()

    def test_sla_rejects_negative_pdb_available_replicas(self) -> None:
        with self.assertRaises(ValidationError):
            SlaThresholds(0, 95.0, -1).validate()

    def test_second_snapshot_computed_properties_sum_correctly(self) -> None:
        snap = SecondSnapshot(
            second=5,
            demand_rps=500,
            old_ready=4,
            new_ready=2,
            warming=1,
            prestop_draining=1,
            sigterm_draining=0,
            sigkilled_this_sec=0,
            http_502_dropped=12,
            http_503_dropped=8,
            pool_saturation_pct=65.0,
            readiness_probe_green_pct=100.0,
        )
        self.assertEqual(snap.total_ready, 6)
        self.assertEqual(snap.total_dropped, 20)

    def test_load_policy_fails_on_missing_file(self) -> None:
        with self.assertRaises(ValidationError):
            load_policy("/nonexistent/path/policy.json")

    def test_load_policy_fails_on_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not-json", encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_policy(bad)

    def test_load_policy_fails_on_non_dict_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "list.json"
            bad.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_policy(bad)

    def test_load_policy_fails_when_required_keys_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "missing.json"
            bad.write_text(json.dumps({"schema_version": "1.0"}), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_policy(bad)

    def test_load_policy_fails_when_profiles_empty(self) -> None:
        policy_raw = json.loads(
            (Path(__file__).resolve().parents[1] / "config" / "policy.json").read_text("utf-8")
        )
        policy_raw["profiles"] = {}
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "empty_profiles.json"
            bad.write_text(json.dumps(policy_raw), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_policy(bad)
