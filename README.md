<p align="center">
  <img src="docs/banner.svg" alt="ecs-k8s-rollout-blast-sim hero banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/kreddythumma/ecs-k8s-rollout-blast-sim/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/kreddythumma/ecs-k8s-rollout-blast-sim/ci.yml?branch=main&label=CI" alt="CI status"></a>
  <a href="https://kreddythumma.github.io/ecs-k8s-rollout-blast-sim/"><img src="https://img.shields.io/badge/Interactive_Explorer-GitHub_Pages-0284c7" alt="Interactive Explorer"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776ab" alt="Python versions"></a>
  <a href="docs/metrics.json"><img src="https://img.shields.io/badge/tests-87%20passing-10b981" alt="87 passing tests"></a>
  <a href="docs/metrics.json"><img src="https://img.shields.io/badge/coverage-98.72%25-10b981" alt="98.72 percent line coverage"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <strong>Deterministic fleet rollout blast-radius simulator for Spring Boot payment microservices across AWS ECS, Kubernetes, and Azure Container Apps.</strong>
</p>

## The Structural Impossibility

A green per-pod readiness probe during a rolling deploy cannot guarantee zero-downtime capacity,
because readiness checks measure single-container liveness rather than fleet-level drain overlap
and PodDisruptionBudget headroom.

Three questions this simulator answers that `/actuator/health/readiness` structurally cannot:

1. While every surviving pod reports HTTP 200 readiness, how many payment requests still fail with
   HTTP 502 (routed to a terminating pod before `kube-proxy` or ALB deregistration finishes) and
   HTTP 503 (HikariCP connection-pool saturation during surge warmup)?
2. How many extra rollout seconds and concurrent surge containers must you pay to drive dropped
   payment requests to zero across Kubernetes, AWS ECS, and Azure Container Apps?
3. When a tuned rollout records zero dropped requests across a finite test suite, what is the
   honest statistical upper bound on the failure rate that the sample can actually rule out?

## Uncomfortable Headline Numbers

- **100.0% green** per-pod readiness probes under `DEFAULT_UNSAFE` still hide **4,385 dropped payment requests** (**3,372 HTTP 502** stale-routing resets and **1,013 HTTP 503** pool-saturation rejections) during a **29s rollout**.
- Reaching **0 dropped requests** on Kubernetes (`K8S_TUNED_PRESTOP_PDB`) is **+21s slower** (**50s total**), because safe surge warmup, `preStop` sleep, and phased drain waves cannot be free.
- Zero drops across **40 clean trials** is not a proven 0% incident rate: the honest 1/N resolution floor is **2.50% (1 in 40)** with a **7.50% upper bound** at 95% confidence, and proving a <= 0.1% failure rate at 95% confidence requires **2,995 clean rollouts**.

Every figure in this document is produced by executed code (`87 tests`, `98.72% line coverage`)
and verified directly against `README.md` by `tools/check_numbers.py` on every CI run.

## Quickstart

### Prerequisites
- Python 3.11+ (`PyYAML` for Kubernetes/Azure YAML contract parsing)
- No cloud credentials, no API keys, no Docker daemon, and no network access required

### Linux / macOS

```sh
git clone https://github.com/kreddythumma/ecs-k8s-rollout-blast-sim.git
cd ecs-k8s-rollout-blast-sim

# Produce the headline comparison table immediately
PYTHONPATH=src python3 -m ecs_k8s_rollout_blast_sim compare

# Run full offline verification (hygiene, lint, 87 tests + AST coverage, README receipts)
make verify
# Or via POSIX shell directly:
./scripts/verify.sh
```

### Windows

```bat
git clone https://github.com/kreddythumma/ecs-k8s-rollout-blast-sim.git
cd ecs-k8s-rollout-blast-sim

set PYTHONPATH=src
python -m ecs_k8s_rollout_blast_sim compare

verify.bat
```

## Claim 1: Green Readiness Probes Hide 4,385 Dropped Payment Requests

Under Kubernetes defaults (`maxUnavailable=2`, `maxSurge=1`, `preStop=0s`, `terminationGracePeriodSeconds=10s`),
the Deployment controller terminates two old pods immediately before replacement pods complete
their 10-second Spring Boot warmup. Because `kube-proxy` takes 6 seconds (`endpoint_removal_lag_s`)
to remove terminating endpoints, traffic continues hitting closed Tomcat listeners (HTTP 502),
while the four surviving pods saturate their HikariCP pools during the traffic burst (HTTP 503).
Every remaining ready pod returns HTTP 200 to `/actuator/health/readiness`.

| Profile | Platform | Readiness Probe | HTTP 502 | HTTP 503 | Total Drops | Rollout Duration | Delta vs Default | Peak Pods | SLA |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `DEFAULT_UNSAFE` | kubernetes | 100.0% green | 3,372 | 1,013 | 4,385 | 29s | base | 10 | FAIL |
| `K8S_TUNED_PRESTOP_PDB` | kubernetes | 100.0% green | 0 | 0 | 0 | 50s | +21s slower | 12 | PASS |
| `AWS_ECS_BLUE_GREEN_SURGE` | aws_ecs | 100.0% green | 0 | 0 | 0 | 33s | +4s over default | 12 | PASS |
| `AZURE_ACA_PARITY` | azure_aca | 100.0% green | 0 | 0 | 0 | 39s | +10s over default | 12 | PASS |

**What safety costs vs what it buys:**
- **Kubernetes (`K8S_TUNED_PRESTOP_PDB`):** eliminates all 4,385 drops by enforcing `maxUnavailable=0`, `maxSurge=2`, `preStop=10s`, and `PDB minAvailable=5`, paying **+21s slower** rollouts (**50s total**).
- **AWS ECS (`AWS_ECS_BLUE_GREEN_SURGE`):** **ECS completes in 33s** (**+4s over default**) with **0 dropped requests** using `minimumHealthyPercent=100` and `maximumPercent=200` (15s ALB deregistration), at the cost of launching all 6 replacement containers simultaneously.
- **Azure Container Apps (`AZURE_ACA_PARITY`):** **Azure Container Apps completes in 39s** (**+10s over default**) with **0 dropped requests** using `activeRevisionsMode: Multiple` and 3-replica surge headroom.

## Claim 2: Cross-Platform Contract Parity and the Grace-Period Cliff

Platform manifests are parsed directly from `contracts/` by `contracts.py` rather than hand-copied:

| Platform | Contract Source | Replicas | Max Surge | Max Unavail | preStop / Dereg | Grace Budget | Safety Margin | Audit |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `kubernetes` | `contracts/k8s/payment_deployment.yml` | 6 | 2 | 0 | 10s | 30s | +12s | PASS |
| `aws_ecs` | `contracts/ecs/payment_service_ecs.json` | 6 | 6 | 0 | 15s | 30s | +7s | PASS |
| `azure_aca` | `contracts/azure/container_app_revision.yml` | 6 | 3 | 0 | 10s | 30s | +12s | PASS |

Experiment 2 sweeps 48 combinations of `maxSurge`, `preStop`, and `terminationGracePeriodSeconds`
in `docs/experiments/exp2_surge_grace_tradeoff.json`, confirming that zero drops require both
`preStop >= endpoint_removal_lag_s` and strict grace headroom `preStop + inflight_drain < terminationGracePeriodSeconds`.

## Claim 3: Honest Clean-Rollout Resolution Floor

Running `K8S_TUNED_PRESTOP_PDB` across 40 deterministically seeded burst-arrival offsets yields
**40 clean trials** (0 observed failures). Reporting that as "0% failure risk" is dishonest:

| Metric | Value | Meaning |
| :--- | :---: | :--- |
| Clean trials observed | 40 / 40 | Zero drops across all seeded burst timings |
| Honest 1/N resolution floor | 2.50% (1 in 40) | Smallest non-zero rate distinguishable by N=40 |
| Rule-of-three 95% upper bound | 7.50% upper bound | True failure rate could still be up to 7.50% |
| Clean rollouts for <= 1.0% @ 95% | 299 | Minimum consecutive clean rollouts required |
| Clean rollouts for <= 0.1% @ 95% | 2,995 clean rollouts | Minimum consecutive clean rollouts required |

## War Story: The Off-by-One `terminationGracePeriodSeconds` Boundary

**Symptom:** While sweeping `preStop=10s` and `inflight_drain=8s`, setting `terminationGracePeriodSeconds=18s`
appeared algebraically exact (`10 + 8 = 18`). An early version of the drain tick checked drain
completion before checking kubelet's hard SIGKILL timer, silently reporting 0 drops at `18s`.

**Root Cause:** In real kubelet termination ordering, the `terminationGracePeriodSeconds` deadline
starts ticking the moment `preStop` begins. When `preStop + inflight_drain == terminationGracePeriodSeconds`
(margin = `0s`), kubelet delivers `SIGKILL` on the exact boundary second while Tomcat and HikariCP
are flushing the final in-flight payment commit.

**Fix and Measured Impact:** Reordered the discrete-second state machine so `SIGKILL` takes
precedence at `term_elapsed_s >= termination_grace_s`, enforced strict inequality
(`preStop + inflight_drain < terminationGracePeriodSeconds`, margin >= 1s) in both
`simulator.check_grace_budget()` and `contracts/java/GracefulShutdownHook.java`, and pinned 10
regression tests in `tests/test_war_story_regression.py`. At `18s` grace, the simulator now
surfaces **6 pods SIGKILLed** and **6 HTTP 502 resets**; bumping grace to `19s` (+1s margin)
eliminates every SIGKILL. See [ADR-001](docs/adr/ADR-001-fleet-drain-overlap-over-readiness-probes.md).

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="ecs-k8s-rollout-blast-sim architecture diagram" width="100%">
</p>

<details>
<summary>Diagram source (plain text)</summary>

```text
[config/policy.json + contracts/{k8s,ecs,azure,java}]
                        |
                        v
[simulator.py (discrete-second tick) + contracts.py (parity mapper) + compute_resolution_floor()]
                        |
                        v
[cli.py (exit 0/1/2) | docs/experiments/*.json | docs/metrics.json | docs/index.html + charts]
```

</details>

## Visual Evidence and Terminal Replay

### Experiment 1 and Experiment 2 Charts

<p align="center">
  <img src="docs/charts/exp1_drops_vs_duration.png" alt="Experiment 1 drops vs rollout duration chart" width="96%">
</p>

<p align="center">
  <img src="docs/charts/exp2_grace_boundary_heatmap.png" alt="Experiment 2 grace period boundary heatmap" width="76%">
</p>

### Terminal Replay (Real Captured Stdout)

The animation below is a replay of real captured stdout from `compare`, `audit-contracts`,
`resolution-floor`, and `tools/check_numbers.py`, paced by each command's measured wall time
(see [docs/video/manifest.json](docs/video/manifest.json) for exact exit codes and durations, or
open [docs/video/demo.mp4](docs/video/demo.mp4) for higher resolution).

<p align="center">
  <img src="docs/video/demo.gif" alt="Real captured CLI stdout replay" width="92%">
</p>

An interactive, zero-CDN report explorer is also committed at [`docs/index.html`](docs/index.html)
(published via GitHub Pages at `https://kreddythumma.github.io/ecs-k8s-rollout-blast-sim/`).

## Multi-Language Contracts and Awkward Edge Cases

The repository includes real platform contracts and awkward boundary cases tested automatically:
- `contracts/k8s/payment_deployment.yml`: Kubernetes `Deployment` + `PodDisruptionBudget` with `preStop` sleep and Spring Boot graceful shutdown env vars.
- `contracts/ecs/payment_service_ecs.json`: AWS ECS Fargate service with `minimumHealthyPercent: 100`, `maximumPercent: 200`, `deploymentCircuitBreaker`, and 15s ALB deregistration delay.
- `contracts/azure/container_app_revision.yml`: Azure Container Apps `Multiple` revision mode with `minReplicas: 6`, `maxReplicas: 9`, and 30s grace.
- `contracts/java/GracefulShutdownHook.java`: Dependency-free Java contract asserting `preStopSleep + inflightDrainTimeout < terminationGracePeriod`.
- Awkward test fixtures: exact `18s` zero-margin boundary, `preStop > terminationGracePeriodSeconds` (pod killed during `preStop` before `SIGTERM`), zero-traffic quiet rollouts, overloaded bursts exceeding fleet capacity, and missing/malformed YAML/JSON contracts.

## What This Cannot Measure

This repository is intentionally offline and deterministic ([ADR-002](docs/adr/ADR-002-deterministic-discrete-second-model-over-live-cluster.md), [ADR-003](docs/adr/ADR-003-measurement-boundary-offline-drain-vs-iptables-alb-lag.md)). It **cannot** measure:

1. **Tail `kube-proxy` iptables/IPVS propagation jitter:** `endpoint_removal_lag_s` is a declared
   input (`6s` in `config/policy.json`), not observed from a live cluster's EndpointSlice controller.
2. **AWS ALB target-group deregistration variance and HTTP keep-alive pinning:** Real clients
   holding long-lived HTTP/1.1 or gRPC connections across an ALB or Envoy proxy can observe drops
   even when deregistration delay exceeds average request latency.
3. **JVM JIT warmup and GC pauses:** `startup_warmup_s` (`10s`) and `avg_request_latency_ms`
   (`250ms`) are declared constants rather than live Spring Boot actuator histograms.

Every declared timing parameter lives in `config/policy.json` so operators can plug in empirical
p99 measurements from staging or production without changing simulator code.

## Layout, Exit Codes, and Reproduction

```text
ecs-k8s-rollout-blast-sim/
  config/policy.json                 # Workload, HikariCP pool, SLA, and 4 rollout profiles
  contracts/                         # K8s YAML, ECS JSON, Azure ACA YAML, Java shutdown hook
  src/ecs_k8s_rollout_blast_sim/     # Core simulator, contract auditor, reporting, CLI
  tests/                             # 87 property-named tests (including 10 war-story pins)
  experiments/run_all.py             # Generates docs/experiments/exp1..3.json
  tools/                             # Offline test/coverage, lint, hygiene, receipts, evidence
  docs/                              # ADRs, charts, SVG banner/diagram, video, GitHub Pages
  assets/social-preview.png          # 1280x640 OpenGraph card
```

### CLI Exit Codes
- `0`: Simulation or contract audit satisfied all SLA / drain safety invariants.
- `1`: Invalid CLI arguments, unknown profile, missing file, or malformed policy/contract.
- `2`: Policy violation detected (the tool ran cleanly and answered "unsafe": dropped requests or contract safety failure).

### Make Targets
- `make hygiene`: Enforces zero em dashes, clean git history, valid CI YAML, and exact badge slugs.
- `make lint`: Zero-dependency AST syntax and `<= 100` character line-length check.
- `make test`: Runs `tools/run_tests.py` (`unittest` + stdlib `trace` AST coverage, floor 95.0%).
- `make experiments`: Re-runs all three deterministic experiments into `docs/experiments/`.
- `make receipts`: Rebuilds `docs/metrics.json` and verifies all anchored phrases in `README.md`.
- `make verify`: Runs `hygiene`, `lint`, `test`, and `tools/check_numbers.py` offline. `check_numbers.py` matches anchored phrases (for example, `4,385 dropped payment requests`) directly in `README.md` rather than bare digits so stale prose fails CI immediately.

## Tech Stack and Architecture Decisions

| Technology | Role | Why Chosen Here |
| :--- | :--- | :--- |
| Python 3.11+ stdlib (`unittest`, `trace`, `hashlib`) | Core engine, test runner, AST coverage | Zero-dependency offline determinism across Python 3.11, 3.12, and 3.13 |
| PyYAML | Contract parser & CI YAML validator | Parses real Kubernetes and Azure Container Apps YAML manifests directly |
| Kubernetes YAML / ECS JSON / Azure YAML / Java | Multi-language platform contracts | Ground parity checks in actual deployment artefacts rather than mock dicts |
| Matplotlib + Pillow + ffmpeg | Charts, OpenGraph card, terminal replay | Reproducible visual evidence generated directly from measured JSON |
| Vanilla HTML/CSS/JS (`docs/index.html`) | GitHub Pages interactive explorer | Zero-CDN static bundle that works offline and never breaks on external hosts |

### Architecture Decision Records
- [ADR-001: Fleet Drain-Overlap Simulation Over Single-Pod Readiness Checks](docs/adr/ADR-001-fleet-drain-overlap-over-readiness-probes.md)
- [ADR-002: Boring Choice: Deterministic Discrete-Second Fleet Model Over Live Kind/ECS Cluster](docs/adr/ADR-002-deterministic-discrete-second-model-over-live-cluster.md)
- [ADR-003: Measurement Boundary: Offline Drain Model vs kube-proxy iptables and ALB Lag](docs/adr/ADR-003-measurement-boundary-offline-drain-vs-iptables-alb-lag.md)

## The Pivot and Future Work

**The Pivot (intentionally out of scope):** Live cluster execution (Kind/EKS/ECS load injection)
is intentionally omitted from v1.0.0. Trigger condition to add it: a team already running staging
rollout load tests that wants to feed empirical p99 EndpointSlice lag and ALB deregistration
histograms directly into `config/policy.json`.

**Future Work (v2):**
- Ingest Prometheus `kube_endpointslice_sync_duration_seconds` histograms to replace fixed `endpoint_removal_lag_s` with empirical p95/p99 distributions.
- Model HTTP/2 and gRPC connection pinning where long-lived streams bypass per-request round-robin rebalancing.
- Add Argo Rollouts canary step weights (`setWeight` + `pause`) alongside native Deployment `RollingUpdate`.
- **First metric to watch in production:** Ratio of HTTP 502 responses during deployment windows to total terminated pods (`http_502_per_terminated_pod`), tracked alongside `terminationGracePeriodSeconds` headroom.
