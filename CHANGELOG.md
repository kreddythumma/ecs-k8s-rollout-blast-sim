# Changelog

All notable changes to `ecs-k8s-rollout-blast-sim` are documented in this file.

## [1.0.0] - 2026-12-18

### Added
- Committed visual evidence: dark-mode SVG hero banner (`docs/banner.svg`), light-background
  architecture diagram (`docs/architecture.svg`), matplotlib experiment charts (`docs/charts/`),
  1280x640 OpenGraph social preview (`assets/social-preview.png`), and real-stdout terminal replay
  (`docs/video/demo.gif`, `docs/video/demo.mp4`, `docs/video/manifest.json`).
- Zero-CDN interactive GitHub Pages explorer (`docs/index.html` + `docs/.nojekyll`) with animated
  gradient mesh header, glassmorphism bento-grid KPI cards, light/dark theme toggle, and platform
  parity tabs.
- Architecture Decision Records (`docs/adr/ADR-001` through `ADR-003`) and full machine-checked
  `README.md`.

## [0.3.0] - 2026-12-18

### Added
- 87 property-named unit and regression tests achieving 98.72% AST line coverage, including pinned
  regression tests for the off-by-one `terminationGracePeriodSeconds` vs `preStop` sleep overlap.
- Three deterministic experiments (`experiments/run_all.py`) writing JSON artefacts to
  `docs/experiments/`.
- Offline verification tooling (`tools/run_tests.py`, `tools/check_lint.py`,
  `tools/check_repo_hygiene.py`, `tools/collect_metrics.py`, `tools/check_numbers.py`) and GitHub
  Actions Python 3.11-3.13 CI matrix (`.github/workflows/ci.yml`).

## [0.2.0] - 2026-12-18

### Added
- Discrete-second fleet rollout blast-radius simulator (`src/ecs_k8s_rollout_blast_sim/simulator.py`)
  tracking HTTP 502 stale-routing/SIGKILL drops, HTTP 503 connection-pool saturation, PDB
  violations, and rollout duration deltas.
- Multi-platform contract parser and parity auditor (`contracts.py`) for Kubernetes, AWS ECS, and
  Azure Container Apps manifests.
- Diagnostic CLI (`cli.py`) with `compare`, `simulate`, `audit-contracts`, and `resolution-floor`
  subcommands and structured exit codes (`0`, `1`, `2`).

## [0.1.0] - 2026-12-18

### Added
- Repository scaffold, `pyproject.toml`, `Dockerfile`, `Makefile`, POSIX `scripts/verify.sh`,
  Windows `verify.bat`, `.gitattributes`, configurable `config/policy.json`, and multi-language
  deployment contracts (`contracts/k8s`, `contracts/ecs`, `contracts/azure`, `contracts/java`).
