"""Property-named tests for Kubernetes, AWS ECS, and Azure Container Apps contracts."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.contracts import (
    audit_all_contracts,
    audit_azure_contract,
    audit_ecs_contract,
    audit_k8s_contract,
)
from ecs_k8s_rollout_blast_sim.models import ValidationError


class TestContractsParity(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_policy()
        self.workload = self.policy.workload
        self.repo_root = Path(__file__).resolve().parents[1]

    def test_all_committed_platform_contracts_pass_drain_and_headroom_audit(self) -> None:
        audits = audit_all_contracts(self.workload)
        self.assertEqual(len(audits), 3)
        for item in audits:
            self.assertTrue(item.passed, f"{item.platform} failed: {item.issues}")
            self.assertEqual(item.desired_replicas, 6)
            self.assertEqual(item.max_unavailable, 0)
            self.assertGreater(item.grace_margin_s, 0)

    def test_k8s_contract_parses_deployment_surge_prestop_and_pdb_floor(self) -> None:
        res = audit_k8s_contract(
            self.repo_root / "contracts" / "k8s" / "payment_deployment.yml",
            self.workload,
        )
        self.assertEqual(res.platform, "kubernetes")
        self.assertEqual(res.max_surge, 2)
        self.assertEqual(res.prestop_or_deregistration_s, 10)
        self.assertEqual(res.termination_grace_s, 30)
        self.assertEqual(res.pdb_or_min_healthy, 5)
        self.assertEqual(res.grace_margin_s, 12)

    def test_ecs_contract_maps_minimum_healthy_100_and_max_200_to_surge_6(self) -> None:
        res = audit_ecs_contract(
            self.repo_root / "contracts" / "ecs" / "payment_service_ecs.json",
            self.workload,
        )
        self.assertEqual(res.platform, "aws_ecs")
        self.assertEqual(res.max_surge, 6)
        self.assertEqual(res.max_unavailable, 0)
        self.assertEqual(res.prestop_or_deregistration_s, 15)
        self.assertEqual(res.grace_margin_s, 7)

    def test_azure_contract_maps_multiple_revisions_and_scale_bounds_to_surge_3(self) -> None:
        res = audit_azure_contract(
            self.repo_root / "contracts" / "azure" / "container_app_revision.yml",
            self.workload,
        )
        self.assertEqual(res.platform, "azure_aca")
        self.assertEqual(res.max_surge, 3)
        self.assertEqual(res.max_unavailable, 0)
        self.assertEqual(res.prestop_or_deregistration_s, 10)
        self.assertEqual(res.grace_margin_s, 12)

    def test_k8s_audit_flags_missing_prestop_and_nonzero_max_unavailable(self) -> None:
        unsafe_yaml = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: unsafe-svc
spec:
  replicas: 6
  strategy:
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 2
  template:
    spec:
      terminationGracePeriodSeconds: 10
      containers:
        - name: app
          image: app:1
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "unsafe.yml"
            p.write_text(unsafe_yaml, encoding="utf-8")
            res = audit_k8s_contract(p, self.workload)
            self.assertFalse(res.passed)
            self.assertGreaterEqual(len(res.issues), 3)

    def test_k8s_audit_raises_validation_error_when_deployment_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pdb_only.yml"
            p.write_text("apiVersion: policy/v1\nkind: PodDisruptionBudget\n", encoding="utf-8")
            with self.assertRaises(ValidationError):
                audit_k8s_contract(p, self.workload)

    def test_k8s_audit_raises_validation_error_on_missing_file(self) -> None:
        with self.assertRaises(ValidationError):
            audit_k8s_contract("/no/such/k8s.yml", self.workload)

    def test_ecs_audit_flags_50_percent_minimum_healthy_and_short_deregistration(self) -> None:
        unsafe_ecs = {
            "serviceName": "unsafe-ecs",
            "desiredCount": 6,
            "deploymentConfiguration": {
                "minimumHealthyPercent": 50,
                "maximumPercent": 150,
            },
            "loadBalancers": [{"deregistrationDelaySeconds": 4}],
            "taskDefinition": {"stopTimeoutSeconds": 10},
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "unsafe_ecs.json"
            p.write_text(json.dumps(unsafe_ecs), encoding="utf-8")
            res = audit_ecs_contract(p, self.workload)
            self.assertFalse(res.passed)
            self.assertEqual(res.max_unavailable, 3)

    def test_ecs_audit_raises_validation_error_on_missing_file(self) -> None:
        with self.assertRaises(ValidationError):
            audit_ecs_contract("/no/such/ecs.json", self.workload)

    def test_azure_audit_flags_single_revision_mode_and_missing_prestop_env(self) -> None:
        unsafe_aca = """
name: unsafe-aca
properties:
  configuration:
    activeRevisionsMode: Single
  template:
    terminationGracePeriodSeconds: 10
    scale:
      minReplicas: 6
      maxReplicas: 6
    containers:
      - name: app
        env: []
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "unsafe_aca.yml"
            p.write_text(unsafe_aca, encoding="utf-8")
            res = audit_azure_contract(p, self.workload)
            self.assertFalse(res.passed)
            self.assertEqual(res.max_unavailable, 1)

    def test_azure_audit_raises_validation_error_on_missing_file(self) -> None:
        with self.assertRaises(ValidationError):
            audit_azure_contract("/no/such/aca.yml", self.workload)

    def test_contract_audit_result_to_dict_serializes_passed_boolean_and_issues_list(self) -> None:
        audits = audit_all_contracts(self.workload)
        as_dict = audits[0].to_dict()
        self.assertIsInstance(as_dict["issues"], list)
        self.assertTrue(as_dict["passed"])
