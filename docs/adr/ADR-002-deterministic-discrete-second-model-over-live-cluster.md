# ADR-002: Boring Choice: Deterministic Discrete-Second Fleet Model Over Live Kind/ECS Cluster

- **Status:** Accepted
- **Date:** 2026-12-18
- **Author:** Keerthi Reddy Thumma

## Context

Validating rolling deployment blast radius could be attempted by spinning up a live Kind Kubernetes
cluster or an AWS ECS Fargate service in CI, running a load generator such as `k6` or `hey`, and
counting HTTP 502/503 responses.

In practice, live-cluster tests inside CI fail three engineering criteria:
1. They require cloud credentials or nested container-in-container privileges that break offline
   reproducibility.
2. Runner CPU contention shifts warmup timings and load-generator rates between runs, making exact
   regression pinning impossible.
3. Sweeping 48 surge/preStop/grace configurations plus 40 resolution-floor trials would take over
   an hour per CI run instead of under two seconds.

## Decision

Use a **boring, zero-network, deterministic discrete-second Python model** driven by seeded SHA-256
micro-jitter and real parsed manifests (`contracts/k8s/payment_deployment.yml`,
`contracts/ecs/payment_service_ecs.json`, `contracts/azure/container_app_revision.yml`).

## Consequences

- **Positive:** Any reviewer can clone the repository and execute `make verify` completely offline
  with zero API keys, cloud accounts, or Docker daemon requirements, reproducing every published
  number bit-for-bit across Python 3.11, 3.12, and 3.13.
- **Positive:** Pinned regression tests (including the off-by-one `18s` grace boundary bug) execute
  in milliseconds and never flake on loaded CI runners.
- **Negative:** Live network-plane timing jitter is excluded by construction and must be documented
  explicitly as a measurement boundary (see ADR-003).
