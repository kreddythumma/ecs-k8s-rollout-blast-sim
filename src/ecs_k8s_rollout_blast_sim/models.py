"""Domain dataclasses and boundary validation errors for rollout simulation.

Separating immutable value objects from simulation logic ensures every profile,
snapshot, and contract audit result is serializable, type-checked, and validated
at the boundary before any discrete-second tick executes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


class ValidationError(ValueError):
    """Raised when a workload, rollout profile, or platform contract is invalid."""


@dataclass(frozen=True)
class WorkloadSpec:
    """Deterministic traffic, capacity, and drain physics for a microservice fleet."""

    desired_replicas: int
    baseline_rps: int
    burst_rps: int
    burst_start_s: int
    burst_duration_s: int
    pod_capacity_rps: int
    pool_connections_per_pod: int
    avg_request_latency_ms: int
    inflight_drain_s: int
    endpoint_removal_lag_s: int
    startup_warmup_s: int
    readiness_probe_period_s: int
    readiness_success_threshold: int
    seed: int = 20260418

    def validate(self) -> None:
        """Refuse non-physical or negative workload parameters at the boundary."""
        if self.desired_replicas < 1:
            raise ValidationError("desired_replicas must be >= 1")
        if self.baseline_rps < 0 or self.burst_rps < 0:
            raise ValidationError("baseline_rps and burst_rps must be >= 0")
        if self.burst_start_s < 0 or self.burst_duration_s < 0:
            raise ValidationError("burst_start_s and burst_duration_s must be >= 0")
        if self.pod_capacity_rps < 1:
            raise ValidationError("pod_capacity_rps must be >= 1")
        if self.pool_connections_per_pod < 1:
            raise ValidationError("pool_connections_per_pod must be >= 1")
        if self.avg_request_latency_ms < 1:
            raise ValidationError("avg_request_latency_ms must be >= 1")
        if self.inflight_drain_s < 0 or self.endpoint_removal_lag_s < 0:
            raise ValidationError("drain and endpoint lag durations must be >= 0")
        if self.startup_warmup_s < 1:
            raise ValidationError("startup_warmup_s must be >= 1")
        if self.readiness_probe_period_s < 1 or self.readiness_success_threshold < 1:
            raise ValidationError("readiness probe period and threshold must be >= 1")


@dataclass(frozen=True)
class RolloutProfile:
    """Orchestrator rollout configuration mapped onto common fleet primitives."""

    name: str
    platform: str
    description: str
    max_surge: int
    max_unavailable: int
    min_healthy_replicas: int
    prestop_sleep_s: int
    termination_grace_s: int
    batch_pause_s: int = 0
    pdb_min_available: int = 0

    def validate(self, desired_replicas: int) -> None:
        """Validate rollout bounds against the target replica count."""
        if not self.name.strip():
            raise ValidationError("profile name must be non-empty")
        if self.max_surge < 0 or self.max_unavailable < 0:
            raise ValidationError("max_surge and max_unavailable must be >= 0")
        if self.max_surge == 0 and self.max_unavailable == 0:
            raise ValidationError("max_surge and max_unavailable cannot both be 0")
        if self.max_unavailable >= desired_replicas:
            raise ValidationError("max_unavailable must be < desired_replicas")
        if self.min_healthy_replicas < 0 or self.min_healthy_replicas > desired_replicas:
            raise ValidationError("min_healthy_replicas must be in [0, desired_replicas]")
        if self.prestop_sleep_s < 0 or self.termination_grace_s < 1:
            raise ValidationError("prestop_sleep_s must be >= 0 and termination_grace_s >= 1")
        if self.batch_pause_s < 0:
            raise ValidationError("batch_pause_s must be >= 0")
        if self.pdb_min_available < 0 or self.pdb_min_available > desired_replicas:
            raise ValidationError("pdb_min_available must be in [0, desired_replicas]")


@dataclass(frozen=True)
class SlaThresholds:
    """Service-level guardrails evaluated against every rollout simulation."""

    max_dropped_requests: int
    max_pool_saturation_pct: float
    min_pdb_available_replicas: int

    def validate(self) -> None:
        """Ensure SLA thresholds are physically meaningful."""
        if self.max_dropped_requests < 0:
            raise ValidationError("max_dropped_requests must be >= 0")
        if not (0.0 < self.max_pool_saturation_pct <= 100.0):
            raise ValidationError("max_pool_saturation_pct must be in (0, 100]")
        if self.min_pdb_available_replicas < 0:
            raise ValidationError("min_pdb_available_replicas must be >= 0")


@dataclass(frozen=True)
class PolicyConfig:
    """Complete loaded policy configuration for a target service."""

    schema_version: str
    service_name: str
    workload: WorkloadSpec
    sla: SlaThresholds
    profiles: dict[str, RolloutProfile]


@dataclass(frozen=True)
class SecondSnapshot:
    """Fleet state and dropped request accounting at a single discrete second."""

    second: int
    demand_rps: int
    old_ready: int
    new_ready: int
    warming: int
    prestop_draining: int
    sigterm_draining: int
    sigkilled_this_sec: int
    http_502_dropped: int
    http_503_dropped: int
    pool_saturation_pct: float
    readiness_probe_green_pct: float

    @property
    def total_ready(self) -> int:
        return self.old_ready + self.new_ready

    @property
    def total_dropped(self) -> int:
        return self.http_502_dropped + self.http_503_dropped


@dataclass(frozen=True)
class RolloutResult:
    """Aggregated outcome of one deterministic fleet rollout simulation."""

    profile_name: str
    platform: str
    rollout_duration_s: int
    http_502_dropped: int
    http_503_dropped: int
    total_dropped_requests: int
    total_offered_requests: int
    sigkilled_pods: int
    min_healthy_pods: int
    peak_concurrent_pods: int
    max_pool_saturation_pct: float
    readiness_probe_green_pct: float
    pdb_violation_seconds: int
    grace_margin_s: int
    sla_passed: bool
    snapshots: tuple[SecondSnapshot, ...]

    def to_summary_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable summary without full per-second snapshots."""
        data = asdict(self)
        data.pop("snapshots", None)
        return data


@dataclass(frozen=True)
class ContractAuditResult:
    """Parsed platform contract parameters and safety audit findings."""

    platform: str
    source_path: str
    service_name: str
    desired_replicas: int
    max_surge: int
    max_unavailable: int
    prestop_or_deregistration_s: int
    termination_grace_s: int
    pdb_or_min_healthy: int
    grace_margin_s: int
    issues: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return len(self.issues) == 0

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["issues"] = list(self.issues)
        payload["passed"] = self.passed
        return payload


@dataclass(frozen=True)
class ResolutionFloorResult:
    """Honest statistical resolution floor for N clean rollout trials."""

    profile_name: str
    trials_run: int
    clean_trials: int
    observed_failure_rate: float
    resolution_floor_1_over_n: float
    upper_95_rule_of_three: float
    trials_needed_for_1_pct_at_95: int
    trials_needed_for_0_1_pct_at_95: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
