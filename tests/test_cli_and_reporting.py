"""Property-named tests for CLI exit codes, JSON output, and diagnostic formatting."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from ecs_k8s_rollout_blast_sim.cli import main
from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.contracts import audit_all_contracts
from ecs_k8s_rollout_blast_sim.models import ContractAuditResult
from ecs_k8s_rollout_blast_sim.reporting import (
    format_comparison_table,
    format_contract_audit_table,
    format_resolution_floor,
)
from ecs_k8s_rollout_blast_sim.simulator import compute_resolution_floor, run_all_profiles


class TestCliAndReporting(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_cli_compare_exits_zero_and_prints_all_four_profiles(self) -> None:
        code, stdout, stderr = self._run_cli(["compare"])
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("DEFAULT_UNSAFE", stdout)
        self.assertIn("K8S_TUNED_PRESTOP_PDB", stdout)
        self.assertIn("AWS_ECS_BLUE_GREEN_SURGE", stdout)
        self.assertIn("AZURE_ACA_PARITY", stdout)

    def test_cli_compare_strict_exits_two_when_default_unsafe_fails_sla(self) -> None:
        code, _, _ = self._run_cli(["compare", "--strict"])
        self.assertEqual(code, 2)

    def test_cli_compare_json_emits_valid_json_with_four_keys(self) -> None:
        code, stdout, _ = self._run_cli(["compare", "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout)
        self.assertEqual(len(parsed), 4)
        self.assertGreater(parsed["DEFAULT_UNSAFE"]["total_dropped_requests"], 0)
        self.assertEqual(parsed["K8S_TUNED_PRESTOP_PDB"]["total_dropped_requests"], 0)

    def test_cli_simulate_default_unsafe_exits_two_for_sla_violation(self) -> None:
        code, stdout, _ = self._run_cli(["simulate", "--profile", "DEFAULT_UNSAFE"])
        self.assertEqual(code, 2)
        self.assertIn("FAIL", stdout)

    def test_cli_simulate_tuned_k8s_exits_zero_for_zero_drop_pass(self) -> None:
        code, stdout, _ = self._run_cli(["simulate", "--profile", "K8S_TUNED_PRESTOP_PDB"])
        self.assertEqual(code, 0)
        self.assertIn("PASS", stdout)

    def test_cli_simulate_json_outputs_summary_fields(self) -> None:
        code, stdout, _ = self._run_cli(
            ["simulate", "--profile", "AWS_ECS_BLUE_GREEN_SURGE", "--json"]
        )
        self.assertEqual(code, 0)
        parsed = json.loads(stdout)
        self.assertEqual(parsed["platform"], "aws_ecs")
        self.assertEqual(parsed["total_dropped_requests"], 0)

    def test_cli_simulate_unknown_profile_exits_one_with_stderr(self) -> None:
        code, _, stderr = self._run_cli(["simulate", "--profile", "NO_SUCH_PROFILE"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown profile", stderr)

    def test_cli_audit_contracts_exits_zero_on_committed_contracts(self) -> None:
        code, stdout, _ = self._run_cli(["audit-contracts"])
        self.assertEqual(code, 0)
        self.assertIn("kubernetes", stdout)
        self.assertIn("aws_ecs", stdout)
        self.assertIn("azure_aca", stdout)

    def test_cli_audit_contracts_json_outputs_three_platform_records(self) -> None:
        code, stdout, _ = self._run_cli(["audit-contracts", "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout)
        self.assertEqual(len(parsed), 3)
        self.assertTrue(all(item["passed"] for item in parsed))

    def test_cli_resolution_floor_exits_zero_and_reports_one_over_n(self) -> None:
        code, stdout, _ = self._run_cli(["resolution-floor", "--trials", "40"])
        self.assertEqual(code, 0)
        self.assertIn("2.50%", stdout)
        self.assertIn("2995", stdout)

    def test_cli_resolution_floor_json_outputs_exact_trial_counts(self) -> None:
        code, stdout, _ = self._run_cli(["resolution-floor", "--trials", "20", "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(stdout)
        self.assertEqual(parsed["trials_run"], 20)
        self.assertEqual(parsed["clean_trials"], 20)

    def test_cli_resolution_floor_unknown_profile_exits_one(self) -> None:
        code, _, stderr = self._run_cli(["resolution-floor", "--profile", "BAD"])
        self.assertEqual(code, 1)
        self.assertIn("Unknown profile", stderr)

    def test_cli_invalid_policy_path_exits_one(self) -> None:
        code, _, stderr = self._run_cli(["--policy", "/missing/policy.json", "compare"])
        self.assertEqual(code, 1)
        self.assertIn("Policy file not found", stderr)

    def test_format_contract_audit_table_prints_issue_lines_for_failed_contracts(self) -> None:
        failed = ContractAuditResult(
            platform="kubernetes",
            source_path="bad.yml",
            service_name="svc",
            desired_replicas=6,
            max_surge=1,
            max_unavailable=2,
            prestop_or_deregistration_s=0,
            termination_grace_s=10,
            pdb_or_min_healthy=0,
            grace_margin_s=-2,
            issues=("maxUnavailable=2 allows drops",),
        )
        table = format_contract_audit_table([failed])
        self.assertIn("FAIL", table)
        self.assertIn("[!] kubernetes: maxUnavailable=2 allows drops", table)

    def test_format_comparison_table_and_resolution_floor_include_headers_and_deltas(self) -> None:
        policy = load_policy()
        results = run_all_profiles(policy)
        table = format_comparison_table(results)
        self.assertIn("PROFILE", table)
        self.assertIn("DELTA", table)
        audits = audit_all_contracts(policy.workload)
        self.assertIn("PASS", format_contract_audit_table(audits))
        floor = compute_resolution_floor(
            policy.workload,
            policy.profiles["K8S_TUNED_PRESTOP_PDB"],
            policy.sla,
            trials=10,
        )
        text = format_resolution_floor(floor)
        self.assertIn("10/10", text)
