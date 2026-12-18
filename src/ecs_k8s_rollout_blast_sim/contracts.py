"""Multi-platform deployment contract parser and parity auditor.

Parses real Kubernetes YAML, AWS ECS JSON, and Azure Container Apps YAML
manifests from contracts/ and maps them onto the same fleet drain invariants so
cross-cloud rollout parity is verified from source artefacts rather than hand-typed
tables.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import yaml

from ecs_k8s_rollout_blast_sim.models import ContractAuditResult, ValidationError, WorkloadSpec

DEFAULT_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"
_SLEEP_PATTERN = re.compile(r"sleep\s+(\d+)")


def _parse_prestop_sleep(container: dict[str, Any]) -> int:
    lifecycle = container.get("lifecycle", {})
    prestop = lifecycle.get("preStop", {})
    exec_cfg = prestop.get("exec", {})
    command = exec_cfg.get("command", [])
    joined = " ".join(str(part) for part in command)
    match = _SLEEP_PATTERN.search(joined)
    return int(match.group(1)) if match else 0


def _evaluate_contract_issues(
    *,
    max_unavailable: int,
    prestop_or_deregistration_s: int,
    termination_grace_s: int,
    pdb_or_min_healthy: int,
    desired_replicas: int,
    workload: WorkloadSpec,
) -> tuple[int, tuple[str, ...]]:
    issues: list[str] = []
    grace_margin_s = termination_grace_s - (
        prestop_or_deregistration_s + workload.inflight_drain_s
    )
    if max_unavailable > 0:
        issues.append(
            f"maxUnavailable={max_unavailable} allows ready capacity to drop before surge warms"
        )
    if prestop_or_deregistration_s <= workload.endpoint_removal_lag_s:
        issues.append(
            f"preStop/deregistration ({prestop_or_deregistration_s}s) does not exceed "
            f"endpoint propagation lag ({workload.endpoint_removal_lag_s}s)"
        )
    if grace_margin_s <= 0:
        issues.append(
            f"grace margin is {grace_margin_s}s (must be >= 1s to avoid SIGKILL truncation)"
        )
    if pdb_or_min_healthy < max(1, desired_replicas - 1):
        issues.append(
            f"disruption floor ({pdb_or_min_healthy}) is below safe headroom for "
            f"{desired_replicas} replicas"
        )
    return grace_margin_s, tuple(issues)


def audit_k8s_contract(path: str | Path, workload: WorkloadSpec) -> ContractAuditResult:
    """Parse Kubernetes Deployment + PodDisruptionBudget manifest and check drain safety."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise ValidationError(f"Kubernetes contract not found: {manifest_path}")

    docs = [d for d in yaml.safe_load_all(manifest_path.read_text(encoding="utf-8")) if d]
    deployment = next((d for d in docs if d.get("kind") == "Deployment"), None)
    pdb = next((d for d in docs if d.get("kind") == "PodDisruptionBudget"), None)
    if deployment is None:
        raise ValidationError(f"No Deployment found in {manifest_path}")

    spec = deployment["spec"]
    replicas = int(spec["replicas"])
    rolling = spec.get("strategy", {}).get("rollingUpdate", {})
    max_surge = int(rolling.get("maxSurge", 1))
    max_unavailable = int(rolling.get("maxUnavailable", 1))

    pod_spec = spec["template"]["spec"]
    termination_grace_s = int(pod_spec.get("terminationGracePeriodSeconds", 30))
    containers = pod_spec.get("containers", [])
    prestop_s = _parse_prestop_sleep(containers[0]) if containers else 0
    pdb_min_available = int(pdb["spec"].get("minAvailable", 0)) if pdb else 0

    grace_margin_s, issues = _evaluate_contract_issues(
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=prestop_s,
        termination_grace_s=termination_grace_s,
        pdb_or_min_healthy=pdb_min_available,
        desired_replicas=replicas,
        workload=workload,
    )
    return ContractAuditResult(
        platform="kubernetes",
        source_path=str(manifest_path.as_posix()),
        service_name=str(deployment["metadata"]["name"]),
        desired_replicas=replicas,
        max_surge=max_surge,
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=prestop_s,
        termination_grace_s=termination_grace_s,
        pdb_or_min_healthy=pdb_min_available,
        grace_margin_s=grace_margin_s,
        issues=issues,
    )


def audit_ecs_contract(path: str | Path, workload: WorkloadSpec) -> ContractAuditResult:
    """Parse AWS ECS service JSON and map percent budgets onto replica counts."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise ValidationError(f"ECS contract not found: {manifest_path}")

    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    replicas = int(raw["desiredCount"])
    deploy_cfg = raw["deploymentConfiguration"]
    min_healthy_pct = int(deploy_cfg["minimumHealthyPercent"])
    max_pct = int(deploy_cfg["maximumPercent"])

    min_healthy = math.floor(replicas * min_healthy_pct / 100.0)
    max_total = math.floor(replicas * max_pct / 100.0)
    max_surge = max(0, max_total - replicas)
    max_unavailable = max(0, replicas - min_healthy)

    lbs = raw.get("loadBalancers", [])
    dereg_s = int(lbs[0].get("deregistrationDelaySeconds", 0)) if lbs else 0
    stop_timeout = int(raw.get("taskDefinition", {}).get("stopTimeoutSeconds", 30))

    grace_margin_s, issues = _evaluate_contract_issues(
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=dereg_s,
        termination_grace_s=stop_timeout,
        pdb_or_min_healthy=min_healthy,
        desired_replicas=replicas,
        workload=workload,
    )
    return ContractAuditResult(
        platform="aws_ecs",
        source_path=str(manifest_path.as_posix()),
        service_name=str(raw["serviceName"]),
        desired_replicas=replicas,
        max_surge=max_surge,
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=dereg_s,
        termination_grace_s=stop_timeout,
        pdb_or_min_healthy=min_healthy,
        grace_margin_s=grace_margin_s,
        issues=issues,
    )


def audit_azure_contract(path: str | Path, workload: WorkloadSpec) -> ContractAuditResult:
    """Parse Azure Container Apps revision YAML and check drain and scale parity."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise ValidationError(f"Azure contract not found: {manifest_path}")

    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    props = raw["properties"]
    template = props["template"]
    scale = template["scale"]
    min_replicas = int(scale["minReplicas"])
    max_replicas = int(scale["maxReplicas"])
    max_surge = max(0, max_replicas - min_replicas)
    active_mode = str(props["configuration"].get("activeRevisionsMode", "Single"))
    max_unavailable = 0 if active_mode.lower() == "multiple" else 1

    termination_grace_s = int(template.get("terminationGracePeriodSeconds", 30))
    prestop_s = 0
    containers = template.get("containers", [])
    if containers:
        for env_entry in containers[0].get("env", []):
            if env_entry.get("name") == "PRESTOP_DRAIN_SLEEP_SECONDS":
                prestop_s = int(env_entry["value"])

    grace_margin_s, issues = _evaluate_contract_issues(
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=prestop_s,
        termination_grace_s=termination_grace_s,
        pdb_or_min_healthy=min_replicas,
        desired_replicas=min_replicas,
        workload=workload,
    )
    return ContractAuditResult(
        platform="azure_aca",
        source_path=str(manifest_path.as_posix()),
        service_name=str(raw["name"]),
        desired_replicas=min_replicas,
        max_surge=max_surge,
        max_unavailable=max_unavailable,
        prestop_or_deregistration_s=prestop_s,
        termination_grace_s=termination_grace_s,
        pdb_or_min_healthy=min_replicas,
        grace_margin_s=grace_margin_s,
        issues=issues,
    )


def audit_all_contracts(
    workload: WorkloadSpec,
    contracts_dir: str | Path | None = None,
) -> list[ContractAuditResult]:
    """Audit Kubernetes, AWS ECS, and Azure Container Apps contracts together."""
    root = Path(contracts_dir) if contracts_dir is not None else DEFAULT_CONTRACTS_DIR
    return [
        audit_k8s_contract(root / "k8s" / "payment_deployment.yml", workload),
        audit_ecs_contract(root / "ecs" / "payment_service_ecs.json", workload),
        audit_azure_contract(root / "azure" / "container_app_revision.yml", workload),
    ]
