# ADR-003: Measurement Boundary: Offline Drain Model vs kube-proxy iptables and ALB Lag

- **Status:** Accepted
- **Date:** 2026-12-18
- **Author:** Keerthi Reddy Thumma

## Context

Every offline simulator has a sharp boundary between claims it can prove mathematically and claims
that require live production or staging telemetry. Treating a clean offline simulation as proof of
zero production incidents is an overclaim.

## Decision

Explicitly separate what this repository establishes from what it cannot establish:

### Claims valid offline (identical against a real cluster for the same parameters)
1. **Structural blindness of readiness probes:** A per-pod readiness endpoint cannot observe fleet
   headroom loss or stale routing to terminating peers.
2. **Arithmetic grace-budget invariants:** Whenever `preStop + inflight_drain >= terminationGracePeriodSeconds`,
   kubelet's SIGKILL timer will collide with in-flight request draining.
3. **Cross-platform contract parity:** Mapping Kubernetes `maxSurge`/`maxUnavailable`, AWS ECS
   `minimumHealthyPercent`/`maximumPercent`, and Azure Container Apps `minReplicas`/`maxReplicas`
   onto a single fleet budget catches mismatched configs before deployment.
4. **Statistical resolution floor:** 40 clean trials cannot establish an incident rate below 2.50%
   (1 in 40) or a 95% upper bound below 7.50%.

### Claims out of reach offline (require live staging/production measurement)
1. **Tail `kube-proxy` iptables/IPVS propagation jitter:** Modeled here as a fixed
   `endpoint_removal_lag_s = 6s` parameter in `config/policy.json`, whereas large clusters with
   thousands of services can exhibit long-tail EndpointSlice sync delays.
2. **AWS ALB target-group deregistration variance and HTTP keep-alive reuse:** Modeled as a
   deterministic `deregistrationDelaySeconds` window without modeling client keep-alive pinning.
3. **JVM warmup and GC pause spikes:** Spring Boot JIT compilation and HikariCP cold-connection
   acquisition latencies are represented by fixed `startup_warmup_s` and `avg_request_latency_ms`.

## Consequences

- `README.md` dedicates a standalone "What This Cannot Measure" section to this boundary.
- All declared timing inputs (`endpoint_removal_lag_s`, `inflight_drain_s`, `startup_warmup_s`)
  live in `config/policy.json` so operators can substitute empirical p99 telemetry from their own
  cluster.
