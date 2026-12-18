# ADR-001: Fleet Drain-Overlap Simulation Over Single-Pod Readiness Checks

- **Status:** Accepted
- **Date:** 2026-12-18
- **Author:** Keerthi Reddy Thumma

## Context

Containerized Spring Boot payment microservices expose `/actuator/health/readiness` and
`/actuator/health/liveness` endpoints. During rolling deployments on Kubernetes, AWS ECS, and Azure
Container Apps, deployment pipelines commonly gate progress solely on per-pod readiness probes
returning HTTP 200.

However, readiness probes answer a strictly local question: "Is this single container ready to
accept a request right now?" They cannot observe whether the fleet's active capacity has dipped
below burst demand while replacement pods warm up, nor whether `kube-proxy` or an AWS ALB is still
routing requests to a pod that already received `SIGTERM` and closed its Tomcat listener.

## Decision

Model rollout safety at the **fleet level** using discrete-second state transitions across
`WARMING`, `READY`, `PRESTOP`, `DRAINING`, and `DONE` pods, explicitly tracking:

1. Concurrent ready capacity against burst RPS and HikariCP connection-pool slots (HTTP 503).
2. Stale-endpoint routing window (`endpoint_removal_lag_s` vs `prestop_sleep_s`) causing HTTP 502.
3. Kubelet `terminationGracePeriodSeconds` vs `preStop + inflight_drain` SIGKILL truncation (HTTP 502).
4. PodDisruptionBudget (`minAvailable`) headroom violations per second.

## Consequences

- **Positive:** Exposes why `DEFAULT_UNSAFE` reports 100.0% green readiness probes while dropping
  4,385 payment requests (3,372 HTTP 502 and 1,013 HTTP 503).
- **Positive:** Quantifies the exact rollout duration cost (+21s on Kubernetes, +4s on AWS ECS,
  +10s on Azure Container Apps) required to achieve zero dropped requests.
- **Trade-off:** Requires maintaining explicit workload and drain parameters in `config/policy.json`
  and keeping platform contracts under `contracts/` synchronized with the simulator.
