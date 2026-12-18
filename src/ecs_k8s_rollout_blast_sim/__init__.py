"""Deterministic fleet rollout blast-radius simulator for ECS, Kubernetes, and Azure.

Exposes the core simulation engine, policy loader, multi-platform contract parser,
and resolution-floor calculator so CLI callers, experiments, and tests share one
deterministic code path.
"""

from ecs_k8s_rollout_blast_sim.config import load_policy
from ecs_k8s_rollout_blast_sim.contracts import audit_all_contracts
from ecs_k8s_rollout_blast_sim.models import (
    ContractAuditResult,
    PolicyConfig,
    ResolutionFloorResult,
    RolloutProfile,
    RolloutResult,
    SecondSnapshot,
    SlaThresholds,
    ValidationError,
    WorkloadSpec,
)
from ecs_k8s_rollout_blast_sim.simulator import (
    check_grace_budget,
    compute_resolution_floor,
    run_all_profiles,
    simulate_rollout,
)

__all__ = [
    "ContractAuditResult",
    "PolicyConfig",
    "ResolutionFloorResult",
    "RolloutProfile",
    "RolloutResult",
    "SecondSnapshot",
    "SlaThresholds",
    "ValidationError",
    "WorkloadSpec",
    "audit_all_contracts",
    "check_grace_budget",
    "compute_resolution_floor",
    "load_policy",
    "run_all_profiles",
    "simulate_rollout",
]
