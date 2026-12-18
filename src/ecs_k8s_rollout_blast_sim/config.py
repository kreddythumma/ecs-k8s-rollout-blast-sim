"""Policy configuration loader and validator.

Keeps fleet sizing, traffic bursts, SLA thresholds, and platform rollout profiles
in config/policy.json rather than hardcoding constants inside simulation code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ecs_k8s_rollout_blast_sim.models import (
    PolicyConfig,
    RolloutProfile,
    SlaThresholds,
    ValidationError,
    WorkloadSpec,
)

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "policy.json"


def _require_keys(mapping: dict[str, Any], keys: tuple[str, ...], section: str) -> None:
    missing = [key for key in keys if key not in mapping]
    if missing:
        raise ValidationError(f"Missing required keys in {section}: {', '.join(missing)}")


def load_policy(path: str | Path | None = None) -> PolicyConfig:
    """Load and validate a JSON rollout policy configuration file."""
    policy_path = Path(path) if path is not None else DEFAULT_POLICY_PATH
    if not policy_path.is_file():
        raise ValidationError(f"Policy file not found: {policy_path}")

    try:
        raw = json.loads(policy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in policy file {policy_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValidationError("Policy root must be a JSON object")

    _require_keys(
        raw,
        ("schema_version", "service_name", "workload", "sla", "profiles"),
        "policy root",
    )

    workload_raw = raw["workload"]
    _require_keys(
        workload_raw,
        (
            "desired_replicas",
            "baseline_rps",
            "burst_rps",
            "burst_start_s",
            "burst_duration_s",
            "pod_capacity_rps",
            "pool_connections_per_pod",
            "avg_request_latency_ms",
            "inflight_drain_s",
            "endpoint_removal_lag_s",
            "startup_warmup_s",
            "readiness_probe_period_s",
            "readiness_success_threshold",
        ),
        "workload",
    )
    workload = WorkloadSpec(
        desired_replicas=int(workload_raw["desired_replicas"]),
        baseline_rps=int(workload_raw["baseline_rps"]),
        burst_rps=int(workload_raw["burst_rps"]),
        burst_start_s=int(workload_raw["burst_start_s"]),
        burst_duration_s=int(workload_raw["burst_duration_s"]),
        pod_capacity_rps=int(workload_raw["pod_capacity_rps"]),
        pool_connections_per_pod=int(workload_raw["pool_connections_per_pod"]),
        avg_request_latency_ms=int(workload_raw["avg_request_latency_ms"]),
        inflight_drain_s=int(workload_raw["inflight_drain_s"]),
        endpoint_removal_lag_s=int(workload_raw["endpoint_removal_lag_s"]),
        startup_warmup_s=int(workload_raw["startup_warmup_s"]),
        readiness_probe_period_s=int(workload_raw["readiness_probe_period_s"]),
        readiness_success_threshold=int(workload_raw["readiness_success_threshold"]),
        seed=int(workload_raw.get("seed", 20260418)),
    )
    workload.validate()

    sla_raw = raw["sla"]
    _require_keys(
        sla_raw,
        ("max_dropped_requests", "max_pool_saturation_pct", "min_pdb_available_replicas"),
        "sla",
    )
    sla = SlaThresholds(
        max_dropped_requests=int(sla_raw["max_dropped_requests"]),
        max_pool_saturation_pct=float(sla_raw["max_pool_saturation_pct"]),
        min_pdb_available_replicas=int(sla_raw["min_pdb_available_replicas"]),
    )
    sla.validate()

    profiles_raw = raw["profiles"]
    if not isinstance(profiles_raw, dict) or not profiles_raw:
        raise ValidationError("profiles must be a non-empty JSON object")

    profiles: dict[str, RolloutProfile] = {}
    for name, item in profiles_raw.items():
        _require_keys(
            item,
            (
                "platform",
                "description",
                "max_surge",
                "max_unavailable",
                "min_healthy_replicas",
                "prestop_sleep_s",
                "termination_grace_s",
            ),
            f"profile.{name}",
        )
        profile = RolloutProfile(
            name=name,
            platform=str(item["platform"]),
            description=str(item["description"]),
            max_surge=int(item["max_surge"]),
            max_unavailable=int(item["max_unavailable"]),
            min_healthy_replicas=int(item["min_healthy_replicas"]),
            prestop_sleep_s=int(item["prestop_sleep_s"]),
            termination_grace_s=int(item["termination_grace_s"]),
            batch_pause_s=int(item.get("batch_pause_s", 0)),
            pdb_min_available=int(item.get("pdb_min_available", 0)),
        )
        profile.validate(workload.desired_replicas)
        profiles[name] = profile

    return PolicyConfig(
        schema_version=str(raw["schema_version"]),
        service_name=str(raw["service_name"]),
        workload=workload,
        sla=sla,
        profiles=profiles,
    )
